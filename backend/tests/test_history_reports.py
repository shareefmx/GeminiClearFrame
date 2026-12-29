from pathlib import Path

from fastapi.testclient import TestClient
from tests.fixtures_helper import (
    create_jpeg_with_exiftool_tags,
    create_test_c2pa_signed_png,
)

from app.core.config import Settings, get_settings
from app.main import create_app
from app.models.db import get_db, get_session_factory, init_db
from app.services.storage import resolve_upload_path


def _make_client(tmp_path: Path) -> tuple[TestClient, Settings]:
    settings = Settings(
        data_dir=tmp_path,
        database_url=f"sqlite:///{tmp_path / 'history_test.db'}",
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


def test_history_search_filter_sort_paginate_report_and_delete(tmp_path: Path) -> None:
    client, settings = _make_client(tmp_path)

    ai_png = create_test_c2pa_signed_png(tmp_path / "alpha_ai.png")
    cam_jpg = create_jpeg_with_exiftool_tags(
        tmp_path / "beta_cam.jpg", {"Make": "Sony", "Model": "A7IV"}
    )

    r1 = client.post(
        "/api/inspect", files={"file": ("alpha_ai.png", ai_png.read_bytes(), "image/png")}
    )
    r2 = client.post(
        "/api/inspect", files={"file": ("beta_cam.jpg", cam_jpg.read_bytes(), "image/jpeg")}
    )
    job1_id = r1.json()["jobId"]
    job2_id = r2.json()["jobId"]

    # 1. History stats & pagination
    hist = client.get("/api/history?page=1&page_size=1&sort_by=filename&sort_dir=asc").json()
    assert hist["total"] == 2
    assert len(hist["items"]) == 1
    assert hist["items"][0]["filename"] == "alpha_ai.png"
    assert hist["stats"]["total_inspected"] == 2
    assert hist["stats"]["ai_generated"] == 1
    assert hist["stats"]["no_markers_found"] == 1
    assert len(hist["recent_activity"]) >= 2

    # 2. Search by filename and verdict filter
    filtered = client.get("/api/history?search=beta&verdict=no_markers_found").json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["id"] == job2_id

    # 3. Export JSON report
    rep = client.get(f"/api/jobs/{job1_id}/report")
    assert rep.status_code == 200
    assert "attachment;" in rep.headers["content-disposition"]
    rep_json = rep.json()
    assert rep_json["verdict"] == "ai_generated"
    assert "does not prove" in rep_json["limitations_notice"].lower()
    assert rep_json["job"]["id"] == job1_id

    # 4. Delete job and verify file + record removal
    job2_detail = client.get(f"/api/jobs/{job2_id}").json()
    assert job2_detail["id"] == job2_id
    files_before = list(settings.uploads_dir.iterdir())
    assert len(files_before) == 2

    del_resp = client.delete(f"/api/jobs/{job2_id}")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"deleted": True, "id": job2_id, "files_deleted": True}

    assert client.get(f"/api/jobs/{job2_id}").status_code == 404
    assert len(list(settings.uploads_dir.iterdir())) == 1
    assert resolve_upload_path(settings, list(settings.uploads_dir.iterdir())[0].name).exists()
