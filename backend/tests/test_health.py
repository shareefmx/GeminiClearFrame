import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app
from app.models.db import init_db


def _make_test_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        data_dir=tmp_path,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
    )
    init_db(settings)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def test_health_endpoint_returns_real_tool_status(tmp_path: Path) -> None:
    client = _make_test_client(tmp_path)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    payload = resp.json()

    assert payload["app"] == "MediaLens"
    assert "Understand Your Media" in payload["subtitle"]
    assert payload["status"] in {"ok", "degraded"}
    assert payload["c2pa"]["available"] is True
    assert payload["exiftool"]["available"] is True
    assert payload["ffprobe"]["available"] is True
    assert payload["ffmpeg"]["available"] is True
    assert payload["image_engine"]["available"] is True
    assert payload["video_engine"]["available"] is True
    assert payload["storage"]["ready"] is True
    assert payload["storage"]["retained_hours"] == 24


def test_structured_error_format_for_missing_route(tmp_path: Path) -> None:
    client = _make_test_client(tmp_path)
    resp = client.get("/api/nonexistent")
    assert resp.status_code == 404
    body = json.loads(resp.text)
    assert set(body.keys()) == {"code", "message", "hint"}
