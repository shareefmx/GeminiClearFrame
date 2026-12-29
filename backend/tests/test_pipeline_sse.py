import json
from pathlib import Path

import cv2
from fastapi.testclient import TestClient
from tests.fixtures_helper import (
    create_jpeg_with_exiftool_tags,
    create_test_c2pa_signed_png,
    create_test_mp4,
    tamper_png_idat,
)
from tests.test_watermark import _blend_template_bottom_right, _make_textured_scene

from app.core.config import Settings, get_settings
from app.main import create_app
from app.models.db import get_db, get_session_factory, init_db
from app.services.watermark_detector import build_gemini_star_template


def _make_client(tmp_path: Path) -> tuple[TestClient, Settings]:
    settings = Settings(
        data_dir=tmp_path,
        database_url=f"sqlite:///{tmp_path / 'pipeline_test.db'}",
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


def test_full_pipeline_and_sse_replay_for_c2pa_signed_image(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    signed = create_test_c2pa_signed_png(tmp_path / "c2pa.png")

    resp = client.post(
        "/api/inspect",
        files={"file": ("c2pa.png", signed.read_bytes(), "image/png")},
    )
    assert resp.status_code == 202
    job_id = resp.json()["jobId"]

    detail = client.get(f"/api/jobs/{job_id}").json()
    assert detail["status"] == "completed"
    assert detail["verdict"] == "ai_generated"
    assert detail["c2pa"]["manifest_present"] is True
    assert detail["c2pa"]["manifest_valid"] is True
    assert any(item["strength"] == "signed" for item in detail["evidence"])
    seqs = [ev["seq"] for ev in detail["events"]]
    assert seqs == list(range(1, len(seqs) + 1))

    # Full SSE replay
    sse_full = client.get(f"/api/jobs/{job_id}/events")
    assert sse_full.status_code == 200
    assert "event: job_event" in sse_full.text
    assert "event: done" in sse_full.text

    # Reconnect replay from since_seq=3
    sse_resume = client.get(f"/api/jobs/{job_id}/events?since_seq=3")
    assert sse_resume.status_code == 200
    lines = [
        json.loads(line[len("data: ") :])
        for line in sse_resume.text.splitlines()
        if line.startswith("data: ") and '"step"' in line
    ]
    assert all(item["seq"] > 3 for item in lines)
    assert lines[0]["seq"] == 4


def test_pipeline_tampered_c2pa_camera_gps_and_visible_watermark(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)

    # 1. Tampered C2PA
    signed = create_test_c2pa_signed_png(tmp_path / "signed.png")
    tampered = tamper_png_idat(signed, tmp_path / "tampered.png")
    r_tamper = client.post(
        "/api/inspect",
        files={"file": ("tampered.png", tampered.read_bytes(), "image/png")},
    )
    job_tamper = client.get(f"/api/jobs/{r_tamper.json()['jobId']}").json()
    assert job_tamper["verdict"] == "could_not_verify"
    assert len(job_tamper["evidence"]) >= 1

    # 2. Camera photo with GPS -> no_markers_found
    cam_jpg = create_jpeg_with_exiftool_tags(
        tmp_path / "cam.jpg",
        {
            "Make": "Canon",
            "GPSLatitude": "40.7128",
            "GPSLatitudeRef": "N",
            "GPSLongitude": "74.0060",
            "GPSLongitudeRef": "W",
        },
    )
    r_cam = client.post(
        "/api/inspect",
        files={"file": ("cam.jpg", cam_jpg.read_bytes(), "image/jpeg")},
    )
    job_cam = client.get(f"/api/jobs/{r_cam.json()['jobId']}").json()
    assert job_cam["verdict"] == "no_markers_found"
    assert "does not prove" in job_cam["explanation"].lower()

    # 3. Visible Gemini watermark -> likely_ai_generated + box coordinates
    scene = _make_textured_scene(640, 480)
    star = cv2.resize(build_gemini_star_template(48), (36, 36), interpolation=cv2.INTER_AREA)
    marked = _blend_template_bottom_right(scene, star, alpha=0.82)
    wm_path = tmp_path / "gemini_wm.png"
    cv2.imwrite(str(wm_path), marked)
    r_wm = client.post(
        "/api/inspect",
        files={"file": ("gemini_wm.png", wm_path.read_bytes(), "image/png")},
    )
    job_wm = client.get(f"/api/jobs/{r_wm.json()['jobId']}").json()
    assert job_wm["verdict"] == "likely_ai_generated"
    assert job_wm["watermark"]["detected"] is True
    assert job_wm["watermark"]["kind"] == "gemini_watermark"
    assert job_wm["watermark"]["box"] is not None

    # 4. MP4 video inspection
    mp4 = create_test_mp4(tmp_path / "clip.mp4")
    r_mp4 = client.post(
        "/api/inspect",
        files={"file": ("clip.mp4", mp4.read_bytes(), "video/mp4")},
    )
    job_mp4 = client.get(f"/api/jobs/{r_mp4.json()['jobId']}").json()
    assert job_mp4["status"] == "completed"
    assert job_mp4["verdict"] == "no_markers_found"
    assert "video_container" in job_mp4["metadata"]
