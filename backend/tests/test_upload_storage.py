import hashlib
import io
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings, get_settings
from app.main import create_app
from app.models.db import Job, get_db, get_session_factory, init_db
from app.services.storage import purge_expired_files, resolve_upload_path
from app.services.validate import detect_magic_type, sanitize_filename


def _make_png_bytes(width: int = 32, height: int = 32) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(18, 92, 160)).save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(200, 120, 40)).save(buf, format="JPEG")
    return buf.getvalue()


def _make_webp_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(40, 180, 90)).save(buf, format="WEBP")
    return buf.getvalue()


def _make_client(tmp_path: Path, **overrides: int) -> tuple[TestClient, Settings]:
    settings = Settings(
        data_dir=tmp_path,
        database_url=f"sqlite:///{tmp_path / 'upload_test.db'}",
        **overrides,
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


def test_magic_byte_detection_for_all_supported_formats() -> None:
    assert detect_magic_type(_make_jpeg_bytes()[:32]).mime == "image/jpeg"
    assert detect_magic_type(_make_png_bytes()[:32]).mime == "image/png"
    assert detect_magic_type(_make_webp_bytes()[:32]).mime == "image/webp"

    mp4_header = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2"
    assert detect_magic_type(mp4_header).mime == "video/mp4"

    mov_header = b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x00qt  "
    assert detect_magic_type(mov_header).mime == "video/quicktime"


def test_sanitize_filename_strips_traversal_and_control_chars() -> None:
    assert sanitize_filename("../../etc/passwd.png") == "passwd.png"
    assert sanitize_filename("..\\evil\\clip\x00.mp4") == "clip.mp4"
    assert sanitize_filename("..") == "upload.bin"


def test_upload_valid_png_with_wrong_extension_and_retrieve_job(tmp_path: Path) -> None:
    client, settings = _make_client(tmp_path)
    png_bytes = _make_png_bytes()
    expected_sha = hashlib.sha256(png_bytes).hexdigest()

    resp = client.post(
        "/api/inspect",
        files={"file": ("../../misleading.txt", png_bytes, "text/plain")},
    )
    assert resp.status_code == 202
    job_id = resp.json()["jobId"]

    detail = client.get(f"/api/jobs/{job_id}")
    assert detail.status_code == 200
    data = detail.json()
    assert data["filename"] == "misleading.txt"
    assert data["mime"] == "image/png"
    assert data["size"] == len(png_bytes)
    assert data["sha256"] == expected_sha
    assert data["status"] == "completed"
    assert len(data["events"]) >= 1
    assert data["events"][0]["step"] == "upload"

    # Stored file must use randomized key inside uploads_dir
    stored_files = list(settings.uploads_dir.iterdir())
    assert len(stored_files) == 1
    assert stored_files[0].name.endswith(".png")
    assert stored_files[0].name != "misleading.txt"

    media_resp = client.get(f"/api/jobs/{job_id}/media")
    assert media_resp.status_code == 200
    assert media_resp.content == png_bytes


def test_upload_rejects_wrong_file_type_empty_and_corrupt_image(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)

    bad_type = client.post(
        "/api/inspect",
        files={"file": ("script.png", b"#!/bin/sh\necho pwned\n", "image/png")},
    )
    assert bad_type.status_code == 400
    assert bad_type.json()["code"] == "INVALID_FILE"

    empty = client.post(
        "/api/inspect",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert empty.status_code == 400
    assert empty.json()["code"] == "EMPTY_FILE"

    corrupt_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    corrupt = client.post(
        "/api/inspect",
        files={"file": ("corrupt.png", corrupt_png, "image/png")},
    )
    assert corrupt.status_code == 400
    assert corrupt.json()["code"] == "CORRUPT_IMAGE"


def test_upload_rejects_oversized_image(tmp_path: Path) -> None:
    client, settings = _make_client(tmp_path, max_image_size_bytes=512)
    buf = io.BytesIO()
    Image.frombytes("RGB", (64, 64), os.urandom(64 * 64 * 3)).save(buf, format="PNG")
    png_bytes = buf.getvalue()
    assert len(png_bytes) > 512

    resp = client.post(
        "/api/inspect",
        files={"file": ("large.png", png_bytes, "image/png")},
    )
    assert resp.status_code == 413
    assert resp.json()["code"] == "FILE_TOO_LARGE"
    assert list(settings.uploads_dir.iterdir()) == []


def test_retention_purge_deletes_expired_uploads(tmp_path: Path) -> None:
    client, settings = _make_client(tmp_path, retention_hours=24)
    png_bytes = _make_png_bytes()
    resp = client.post("/api/inspect", files={"file": ("old.png", png_bytes, "image/png")})
    job_id = resp.json()["jobId"]

    session_factory = get_session_factory(settings)
    with session_factory() as db:
        job = db.get(Job, job_id)
        assert job is not None and job.storage_key is not None
        upload_path = resolve_upload_path(settings, job.storage_key)
        assert upload_path.exists()

        # Backdate job & file mtime past 24 hours
        old_time = datetime.now(UTC) - timedelta(hours=25)
        job.created_at = old_time
        db.commit()
        old_ts = old_time.timestamp()
        os.utime(upload_path, (old_ts, old_ts))

        removed = purge_expired_files(db, settings)
        assert removed == 1
        assert not upload_path.exists()
        db.refresh(job)
        assert job.storage_key is None
