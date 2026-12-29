import io
from pathlib import Path

import cv2
from fastapi.testclient import TestClient
from PIL import Image
from tests.fixtures_helper import (
    create_jpeg_with_exiftool_tags,
    create_test_mp4,
)
from tests.test_watermark import _blend_template_bottom_right, _make_textured_scene

from app.core.config import Settings, get_settings
from app.main import create_app
from app.models.db import get_db, get_session_factory, init_db
from app.services.storage import resolve_upload_path
from app.services.validate import detect_magic_type
from app.services.watermark_detector import build_gemini_star_template


def _make_client(tmp_path: Path) -> tuple[TestClient, Settings]:
    settings = Settings(
        data_dir=tmp_path,
        database_url=f"sqlite:///{tmp_path / 'medialens_test.db'}",
    )
    init_db(settings)
    app = create_app()
    session_factory = get_session_factory(settings)

    def override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = override_db
    return TestClient(app), settings


def test_extended_magic_bytes_tiff_bmp_mkv_webm_avi() -> None:
    tiff_buf = io.BytesIO()
    Image.new("RGB", (16, 16), (10, 20, 30)).save(tiff_buf, format="TIFF")
    assert detect_magic_type(tiff_buf.getvalue()[:32]).mime == "image/tiff"

    bmp_buf = io.BytesIO()
    Image.new("RGB", (16, 16), (10, 20, 30)).save(bmp_buf, format="BMP")
    assert detect_magic_type(bmp_buf.getvalue()[:32]).mime == "image/bmp"

    assert (
        detect_magic_type(b"\x1a\x45\xdf\xa3\x93\x42\x82\x88matroska\x00\x00").mime
        == "video/x-matroska"
    )
    assert (
        detect_magic_type(b"\x1a\x45\xdf\xa3\x93\x42\x82\x88webm\x00\x00\x00\x00").mime
        == "video/webm"
    )
    assert detect_magic_type(b"RIFF\x10\x00\x00\x00AVI LIST").mime == "video/x-msvideo"


def test_image_technical_properties_and_three_stage_ncc_scores(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    scene = _make_textured_scene(640, 480)
    star = cv2.resize(build_gemini_star_template(48), (36, 36), interpolation=cv2.INTER_AREA)
    marked = _blend_template_bottom_right(scene, star, alpha=0.82)
    img_path = tmp_path / "gemini_v2.png"
    cv2.imwrite(str(img_path), marked)

    resp = client.post(
        "/api/inspect",
        data={"operation": "image_analyze"},
        files={"file": ("gemini_v2.png", img_path.read_bytes(), "image/png")},
    )
    assert resp.status_code == 202
    detail = client.get(f"/api/jobs/{resp.json()['jobId']}").json()

    assert detail["operation"] == "image_analyze"
    assert detail["technical"]["width"] == 640
    assert detail["technical"]["height"] == 480
    assert detail["technical"]["aspect_ratio"] == "4:3"
    assert detail["watermark"]["detected"] is True
    assert detail["watermark"]["spatial_score"] > 0.7
    assert detail["watermark"]["gradient_score"] >= 0.0
    assert detail["watermark"]["method"] == "three_stage_ncc_read_only"


def test_video_timeline_frames_and_csv_report(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    mp4 = create_test_mp4(tmp_path / "timeline.mp4")

    resp = client.post(
        "/api/inspect",
        data={"operation": "video_analyze"},
        files={"file": ("timeline.mp4", mp4.read_bytes(), "video/mp4")},
    )
    job_id = resp.json()["jobId"]
    detail = client.get(f"/api/jobs/{job_id}").json()

    assert detail["technical"]["video_codec"] is not None
    assert len(detail["frames"]) >= 1
    first_frame = detail["frames"][0]["filename"]
    frame_resp = client.get(f"/api/jobs/{job_id}/frames/{first_frame}")
    assert frame_resp.status_code == 200
    assert frame_resp.headers["content-type"] == "image/png"

    csv_resp = client.get(f"/api/jobs/{job_id}/report?format=csv")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "timeline.mp4" in csv_resp.text


def test_privacy_preview_comments_protection_and_history_preserve_files(tmp_path: Path) -> None:
    client, settings = _make_client(tmp_path)
    jpg = create_jpeg_with_exiftool_tags(
        tmp_path / "personal.jpg",
        {
            "GPSLatitude": "37.7749",
            "GPSLatitudeRef": "N",
            "EXIF:UserComment": "Family trip to Yosemite",
        },
    )
    up = client.post(
        "/api/inspect", files={"file": ("personal.jpg", jpg.read_bytes(), "image/jpeg")}
    )
    job_id = up.json()["jobId"]

    preview = client.get(f"/api/jobs/{job_id}/privacy-preview").json()
    assert preview["eligible"] is True
    assert any(f["category"] == "comments" for f in preview["removable_fields"])

    clean = client.post(f"/api/jobs/{job_id}/clean", json={"remove": ["gps", "comments"]})
    assert clean.status_code == 200

    # Delete history record while preserving original media file
    del_resp = client.delete(f"/api/jobs/{job_id}?delete_files=false")
    assert del_resp.status_code == 200
    assert del_resp.json()["files_deleted"] is False
    assert len(list(settings.uploads_dir.iterdir())) == 1
    assert resolve_upload_path(settings, list(settings.uploads_dir.iterdir())[0].name).exists()


def test_batch_processing_lifecycle_and_global_logs(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (10, 90, 180)).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    batch_resp = client.post(
        "/api/batches",
        data={"name": "Sample Batch"},
        files=[
            ("files", ("one.png", png_bytes, "image/png")),
            ("files", ("two.png", png_bytes, "image/png")),
            ("files", ("bad.txt", b"not an image", "text/plain")),
        ],
    )
    assert batch_resp.status_code == 202
    batch_id = batch_resp.json()["id"]

    status_resp = client.get(f"/api/batches/{batch_id}").json()
    assert status_resp["total_files"] == 3
    assert status_resp["completed_files"] == 2
    assert status_resp["failed_files"] == 1
    assert len(status_resp["jobs"]) == 3

    dash = client.get("/api/dashboard/stats").json()
    assert dash["stats"]["total_inspected"] == 3
    assert dash["stats"]["images_analyzed"] == 2

    logs = client.get("/api/logs?severity=error").json()
    assert logs["total"] >= 1
    assert any("Validation failed" in item["message"] for item in logs["items"])
