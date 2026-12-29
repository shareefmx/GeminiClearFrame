import hashlib
from pathlib import Path

from fastapi.testclient import TestClient
from tests.fixtures_helper import (
    create_jpeg_with_exiftool_tags,
    create_png_with_a1111_params,
    create_test_c2pa_signed_png,
    tamper_png_idat,
)

from app.core.config import Settings, get_settings
from app.main import create_app
from app.models.db import get_db, get_session_factory, init_db
from app.services import cleanup as cleanup_service
from app.services.exif_reader import read_image_metadata


def _make_client(tmp_path: Path) -> tuple[TestClient, Settings]:
    settings = Settings(
        data_dir=tmp_path,
        database_url=f"sqlite:///{tmp_path / 'cleanup_test.db'}",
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


def test_cleanup_removes_gps_serial_owner_and_preserves_original(tmp_path: Path) -> None:
    client, settings = _make_client(tmp_path)
    cam_jpg = create_jpeg_with_exiftool_tags(
        tmp_path / "cam_personal.jpg",
        {
            "Make": "Fujifilm",
            "Model": "X-T5",
            "GPSLatitude": "35.6762",
            "GPSLatitudeRef": "N",
            "GPSLongitude": "139.6503",
            "GPSLongitudeRef": "E",
            "EXIF:SerialNumber": "SN-998877",
            "EXIF:Artist": "Jane Doe",
        },
    )
    raw_bytes = cam_jpg.read_bytes()
    orig_sha = hashlib.sha256(raw_bytes).hexdigest()

    up = client.post("/api/inspect", files={"file": ("cam_personal.jpg", raw_bytes, "image/jpeg")})
    job_id = up.json()["jobId"]

    res = client.post(f"/api/jobs/{job_id}/clean", json={"remove": ["gps", "serial", "owner"]})
    assert res.status_code == 200
    body = res.json()
    assert body["original_sha256"] == orig_sha
    assert body["output_sha256"] != orig_sha
    assert any("GPS" in t for t in body["removed_tags"])
    assert any("SerialNumber" in t for t in body["removed_tags"])
    assert any("Artist" in t for t in body["removed_tags"])

    # Download cleaned file and inspect with ExifTool
    dl = client.get(f"/api/jobs/{job_id}/download")
    assert dl.status_code == 200
    cleaned_path = tmp_path / "downloaded_clean.jpg"
    cleaned_path.write_bytes(dl.content)

    after_meta = read_image_metadata(cleaned_path, settings, "image/jpeg")
    after_keys_lower = " ".join(k.lower() for k in after_meta.tags)
    assert "gpslatitude" not in after_keys_lower
    assert "serialnumber" not in after_keys_lower
    assert "artist" not in after_keys_lower
    # Non-personal camera Make/Model should remain intact (allowlist, not strip-all)
    assert after_meta.tags.get("IFD0:Make") == "Fujifilm"

    # Original uploaded file remains untouched
    orig_files = list(settings.uploads_dir.iterdir())
    assert len(orig_files) == 1
    assert hashlib.sha256(orig_files[0].read_bytes()).hexdigest() == orig_sha


def test_cleanup_preserves_iptc_ai_provenance_while_removing_gps(tmp_path: Path) -> None:
    client, settings = _make_client(tmp_path)
    ai_gps_jpg = create_jpeg_with_exiftool_tags(
        tmp_path / "ai_with_gps.jpg",
        {
            "XMP-iptcExt:DigitalSourceType": "trainedAlgorithmicMedia",
            "GPSLatitude": "51.5074",
            "GPSLatitudeRef": "N",
            "GPSLongitude": "0.1278",
            "GPSLongitudeRef": "W",
        },
    )
    up = client.post(
        "/api/inspect",
        files={"file": ("ai_with_gps.jpg", ai_gps_jpg.read_bytes(), "image/jpeg")},
    )
    job_id = up.json()["jobId"]

    res = client.post(f"/api/jobs/{job_id}/clean", json={"remove": ["gps"]})
    assert res.status_code == 200
    body = res.json()
    assert body["preserved_evidence_count"] >= 1
    assert any(d["status"] == "preserved" and "DigitalSourceType" in d["tag"] for d in body["diff"])

    dl = client.get(f"/api/jobs/{job_id}/download")
    cleaned_path = tmp_path / "cleaned_ai.jpg"
    cleaned_path.write_bytes(dl.content)
    after_meta = read_image_metadata(cleaned_path, settings, "image/jpeg")
    assert any("trainedAlgorithmicMedia" in ev.value for ev in after_meta.evidence)


def test_cleanup_preserves_png_generator_parameters(tmp_path: Path) -> None:
    client, settings = _make_client(tmp_path)
    png_path = create_png_with_a1111_params(tmp_path / "gen_params.png")
    up = client.post(
        "/api/inspect",
        files={"file": ("gen_params.png", png_path.read_bytes(), "image/png")},
    )
    job_id = up.json()["jobId"]

    res = client.post(f"/api/jobs/{job_id}/clean", json={"remove": ["gps"]})
    assert res.status_code == 200
    assert res.json()["preserved_evidence_count"] >= 1

    dl = client.get(f"/api/jobs/{job_id}/download")
    cleaned = tmp_path / "cleaned_gen.png"
    cleaned.write_bytes(dl.content)
    after_meta = read_image_metadata(cleaned, settings, "image/png")
    assert any(ev.source == "png" and ev.field == "parameters" for ev in after_meta.evidence)


def test_cleanup_rejects_c2pa_signed_and_tampered_with_409(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    signed = create_test_c2pa_signed_png(tmp_path / "signed.png")
    r1 = client.post(
        "/api/inspect", files={"file": ("signed.png", signed.read_bytes(), "image/png")}
    )
    res1 = client.post(f"/api/jobs/{r1.json()['jobId']}/clean", json={"remove": ["gps"]})
    assert res1.status_code == 409
    assert res1.json()["code"] == "C2PA_PROTECTED"

    tampered = tamper_png_idat(signed, tmp_path / "tampered.png")
    r2 = client.post(
        "/api/inspect", files={"file": ("tampered.png", tampered.read_bytes(), "image/png")}
    )
    res2 = client.post(f"/api/jobs/{r2.json()['jobId']}/clean", json={"remove": ["gps"]})
    assert res2.status_code == 409
    assert res2.json()["code"] == "C2PA_PROTECTED"


def test_failed_cleanup_verification_deletes_output_and_errors(tmp_path: Path, monkeypatch) -> None:
    client, settings = _make_client(tmp_path)
    cam_jpg = create_jpeg_with_exiftool_tags(
        tmp_path / "cam.jpg", {"GPSLatitude": "10.0", "GPSLatitudeRef": "N"}
    )
    up = client.post(
        "/api/inspect", files={"file": ("cam.jpg", cam_jpg.read_bytes(), "image/jpeg")}
    )
    job_id = up.json()["jobId"]

    original_extract = cleanup_service._extract_snapshot
    call_count = {"n": 0}

    def tampered_after_extract(path: Path, mime: str, cfg: Settings):
        call_count["n"] += 1
        snap = original_extract(path, mime, cfg)
        if call_count["n"] == 2:
            # Simulate a broken cleanup where AI evidence disappeared or mutated
            return cleanup_service.ProvenanceSnapshot(
                c2pa_present=snap.c2pa_present,
                evidence_set={("iptc", "DigitalSourceType", "mutated", "unsigned")},
                tags=snap.tags,
            )
        return snap

    monkeypatch.setattr(cleanup_service, "_extract_snapshot", tampered_after_extract)

    res = client.post(f"/api/jobs/{job_id}/clean", json={"remove": ["gps"]})
    assert res.status_code == 500
    assert res.json()["code"] == "CLEANUP_VERIFICATION_FAILED"
    assert list(settings.outputs_dir.iterdir()) == []
    assert client.get(f"/api/jobs/{job_id}/download").status_code == 404

    detail = client.get(f"/api/jobs/{job_id}").json()
    assert any(ev["step"] == "cleanup_failed" and ev["level"] == "error" for ev in detail["events"])
