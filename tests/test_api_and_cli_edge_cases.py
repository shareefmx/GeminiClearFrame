from __future__ import annotations

import io
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from clearframe import cli
from clearframe.config import AppPaths
from clearframe.engines import EngineError, resolve_platform_asset
from clearframe.server import create_app


def _setup_fake_engines(tmp_path: Path) -> AppPaths:
    root = tmp_path / "appdata"
    engines = root / "engines"
    jobs = root / "jobs"
    engines.mkdir(parents=True, exist_ok=True)
    jobs.mkdir(parents=True, exist_ok=True)
    paths = AppPaths(
        data_dir=root,
        engines_dir=engines,
        jobs_dir=jobs,
        db_path=root / "clearframe.db",
        settings_path=root / "settings.json",
        pid_path=root / "server.json",
    )

    for kind in ("image", "video"):
        spec = resolve_platform_asset(kind)
        d = engines / kind
        d.mkdir(parents=True, exist_ok=True)
        exe = d / spec.executable
        exe.write_text(
            "#!/usr/bin/env python3\n"
            "import pathlib, sys\n"
            "args = sys.argv[1:]\n"
            "inp = pathlib.Path(args[args.index('-i') + 1])\n"
            "out = pathlib.Path(args[args.index('-o') + 1])\n"
            "if '--legacy' in args:\n"
            "    print('[SKIP] No visible watermark')\n"
            "    sys.exit(1)\n"
            "out.write_bytes(inp.read_bytes())\n"
            "print('[OK] done')\n"
            "sys.exit(0)\n",
            encoding="utf-8",
        )
        exe.chmod(0o755)
        (d / ".installed.json").write_text(
            json.dumps({"version": spec.version, "archive_sha256": spec.sha256}),
            encoding="utf-8",
        )
    return paths


def _png_bytes(w: int = 120, h: int = 90) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (30, 90, 180)).save(buf, format="PNG")
    return buf.getvalue()


def test_api_error_cases_404_400_409_500_and_empty_queue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import clearframe.server as srv

    paths = _setup_fake_engines(tmp_path)
    app = create_app(paths)
    with TestClient(app, base_url="http://127.0.0.1:8787") as client:
        # Empty queue & stats
        empty = client.get("/api/jobs").json()
        assert empty["total"] == 0
        assert empty["stats"] == {
            "processed": 0,
            "succeeded": 0,
            "skipped": 0,
            "failed": 0,
            "active": 0,
            "total": 0,
        }

        # Static assets & SPA fallback & unknown API 404
        import re

        index_html = client.get("/")
        assert index_html.status_code == 200
        assert "GeminiClearFrame" in index_html.text
        for asset_path in re.findall(r'(?:src|href)="(/assets/[^"]+)"', index_html.text):
            assert client.get(asset_path).status_code == 200
        assert client.get("/logo.png").status_code == 200
        assert client.get("/static/logo.png").status_code == 200
        assert client.get("/workspace").status_code == 200
        assert client.get("/api/nonexistent").status_code == 404

        # Non-local referer on POST rejected
        bad_ref = client.post(
            "/api/settings",
            json={"image": {"threshold": 0.3}},
            headers={"Referer": "https://evil.example.com/attack"},
        )
        assert bad_ref.status_code == 403

        # 404s for missing job ID across all job routes
        missing_id = "00000000-0000-0000-0000-000000000000"
        assert client.get(f"/api/jobs/{missing_id}").status_code == 404
        assert client.get(f"/api/jobs/{missing_id}/events").status_code == 404
        assert client.get(f"/api/jobs/{missing_id}/input").status_code == 404
        assert client.get(f"/api/jobs/{missing_id}/output").status_code == 404
        assert client.get(f"/api/jobs/{missing_id}/metadata").status_code == 404
        assert client.get(f"/api/jobs/{missing_id}/info").status_code == 404
        assert client.post(f"/api/jobs/{missing_id}/retry").status_code == 404
        assert (
            client.post(f"/api/jobs/{missing_id}/metadata", json={"title": "x"}).status_code == 404
        )
        assert (
            client.post(
                f"/api/jobs/{missing_id}/enhance", json={"edit": {"resolution": "1k"}}
            ).status_code
            == 404
        )
        assert client.delete(f"/api/jobs/{missing_id}").status_code == 404

        # Invalid options JSON / non-dict options / bad fallback_region / bad trim range
        png = _png_bytes()
        assert (
            client.post(
                "/api/jobs",
                files={"file": ("a.png", png, "image/png")},
                data={"options": "{broken"},
            ).status_code
            == 400
        )
        assert (
            client.post(
                "/api/jobs",
                files={"file": ("a.png", png, "image/png")},
                data={"options": "[]"},
            ).status_code
            == 400
        )
        assert (
            client.post(
                "/api/jobs",
                files={"file": ("v.mp4", b"\x00\x00\x00\x18ftypisomclip", "video/mp4")},
                data={"options": json.dumps({"fallback_region": "bad;cmd"})},
            ).status_code
            == 400
        )
        assert (
            client.post(
                "/api/jobs",
                files={"file": ("v.mp4", b"\x00\x00\x00\x18ftypisomclip", "video/mp4")},
                data={"options": json.dumps({"edit": {"trim_start": 5.0, "trim_end": 2.0}})},
            ).status_code
            == 400
        )

        # Settings exposes clarity_presets and rejects non-dict section types
        settings_payload = client.get("/api/settings").json()
        assert "vivid" in settings_payload["clarity_presets"]
        assert client.post("/api/settings", json={"image": "not-a-dict"}).status_code == 400
        assert client.post("/api/settings", json={"edit": ["bad"]}).status_code == 400

        # Settings validation errors (including fallback_region & edit)
        assert client.post("/api/settings", json={"image": {"threshold": 9.9}}).status_code == 400
        assert (
            client.post("/api/settings", json={"video": {"fallback_region": "evil"}}).status_code
            == 400
        )
        assert (
            client.post("/api/settings", json={"edit": {"resolution": "999p"}}).status_code == 400
        )
        assert (
            client.post(
                "/api/settings", json={"edit": {"trim_start": 5.0, "trim_end": 2.0}}
            ).status_code
            == 400
        )
        assert client.post("/api/settings", json={"edit": {"resolution": "2k"}}).status_code == 200

        # Skipped job: output 404, metadata POST 409, retry transitions back to completed
        skip_resp = client.post(
            "/api/jobs",
            files={"file": ("skipme.png", png, "image/png")},
            data={"options": json.dumps({"legacy": True})},
        )
        assert skip_resp.status_code == 202
        skip_id = skip_resp.json()["id"]
        for _ in range(40):
            st = client.get(f"/api/jobs/{skip_id}").json()
            if st["status"] == "skipped":
                break
            time.sleep(0.05)
        assert st["status"] == "skipped"
        assert client.get(f"/api/jobs/{skip_id}/output").status_code == 404
        assert (
            client.post(f"/api/jobs/{skip_id}/metadata", json={"title": "blocked"}).status_code
            == 409
        )

        # Retry existing job & enhance using input source
        enh_inp = client.post(
            f"/api/jobs/{skip_id}/enhance",
            json={"edit": {"resolution": "1k"}, "use_source": "input"},
        )
        assert enh_inp.status_code == 202
        enh_id = enh_inp.json()["id"]
        for _ in range(40):
            edet = client.get(f"/api/jobs/{enh_id}").json()
            if edet["status"] == "completed":
                break
            time.sleep(0.05)
        assert edet["status"] == "completed"
        assert client.get(f"/api/jobs/{enh_id}/info").json()["output"]["width"] == 1024

        # Filter, sort, and paginate
        listed = client.get(
            "/api/jobs?status=completed&media_type=image&sort_by=filename&sort_dir=asc&page=1&page_size=1"
        ).json()
        assert listed["total"] == 1
        assert listed["items"][0]["id"] == enh_id
        # Ensure raw paths are never exposed
        assert "input_path" not in listed["items"][0]
        assert "output_path" not in listed["items"][0]

        # Reinstall engines success and failure (500)
        monkeypatch.setattr(srv, "ensure_all_engines", lambda _p, force=True: {})
        assert client.post("/api/engines/reinstall").status_code == 200

        def _boom(_p, force=True):
            raise EngineError("download blocked")

        monkeypatch.setattr(srv, "ensure_all_engines", _boom)
        assert client.post("/api/engines/reinstall").status_code == 500


def test_cli_setup_doctor_healthy_and_stop_edge_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup_fake_engines(tmp_path)
    monkeypatch.setenv("GEMINICLEARFRAME_DATA_DIR", str(paths.data_dir))

    # Doctor returns 0 when engines are installed
    rc = cli.main(["doctor"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "installed" in out
    assert "Pillow" in out

    # Setup command success and EngineError -> 1
    monkeypatch.setattr(cli, "ensure_all_engines", lambda _p, force=False, progress_cb=None: {})
    assert cli.main(["setup", "--force"]) == 0

    def _fail_setup(_p, force=False, progress_cb=None):
        raise EngineError("network down")

    monkeypatch.setattr(cli, "ensure_all_engines", _fail_setup)
    assert cli.main(["setup"]) == 1

    # Stop when no server is running
    assert cli.main(["stop"]) == 0

    # Stop cleans stale corrupt server.json
    paths.pid_path.write_text("{corrupt", encoding="utf-8")
    assert cli.main(["stop"]) == 0
    assert not paths.pid_path.exists()
