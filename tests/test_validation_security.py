from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from clearframe.config import AppPaths
from clearframe.server import create_app, detect_media_magic, sanitize_filename


def _temp_paths(tmp_path: Path) -> AppPaths:
    root = tmp_path / "appdata"
    engines = root / "engines"
    jobs = root / "jobs"
    engines.mkdir(parents=True, exist_ok=True)
    jobs.mkdir(parents=True, exist_ok=True)
    return AppPaths(
        data_dir=root,
        engines_dir=engines,
        jobs_dir=jobs,
        db_path=root / "clearframe.db",
        settings_path=root / "settings.json",
        pid_path=root / "server.json",
    )


def test_magic_bytes_and_filename_sanitization() -> None:
    assert detect_media_magic(b"\xff\xd8\xff\xe0test") == ("image", ".jpg")
    assert detect_media_magic(b"\x89PNG\r\n\x1a\nrest") == ("image", ".png")
    assert detect_media_magic(b"RIFF1234WEBPrest") == ("image", ".webp")
    # Short partial header should safely return None rather than crashing
    assert detect_media_magic(b"RIFF1234") is None
    assert detect_media_magic(b"BM12345") == ("image", ".bmp")
    assert detect_media_magic(b"\x00\x00\x00\x18ftypisomrest") == ("video", ".mp4")
    assert detect_media_magic(b"\x00\x00\x00\x14ftypqt  rest") == ("video", ".mov")
    assert detect_media_magic(b"\x1a\x45\xdf\xa3matroska") == ("video", ".mkv")
    assert detect_media_magic(b"#!/bin/sh\necho hi") is None

    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("my photo (1).png") == "my_photo_1_.png"


def test_rejects_non_local_host_and_origin(tmp_path: Path) -> None:
    app = create_app(_temp_paths(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1:8787") as client:
        ok = client.get("/api/health")
        assert ok.status_code == 200

        bad_host = client.get("/api/health", headers={"Host": "evil.example.com"})
        assert bad_host.status_code == 403

        bad_origin = client.get("/api/health", headers={"Origin": "https://evil.example.com"})
        assert bad_origin.status_code == 403

        bad_post = client.post(
            "/api/settings",
            json={"image": {"threshold": 0.3}},
            headers={"Origin": "http://attacker.local"},
        )
        assert bad_post.status_code == 403


def test_upload_rejects_invalid_and_oversized_files(tmp_path: Path, monkeypatch) -> None:
    import clearframe.server as srv

    app = create_app(_temp_paths(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1:8787") as client:
        bad = client.post(
            "/api/jobs",
            files={"file": ("script.png", b"not-a-png-file", "image/png")},
        )
        assert bad.status_code == 400

        empty = client.post(
            "/api/jobs",
            files={"file": ("empty.png", b"", "image/png")},
        )
        assert empty.status_code == 400

        monkeypatch.setattr(srv, "MAX_IMAGE_BYTES", 32)
        oversized = client.post(
            "/api/jobs",
            files={"file": ("big.png", b"\x89PNG\r\n\x1a\n" + b"0" * 64, "image/png")},
        )
        assert oversized.status_code == 413
