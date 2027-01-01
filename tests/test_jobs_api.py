from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from clearframe.config import AppPaths
from clearframe.engines import resolve_platform_asset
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
            "print('  [####################--------------------] 50% (1/2)')\n"
            "out.write_bytes(inp.read_bytes() + b'CLEAN')\n"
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


def test_dashboard_html_and_api_lifecycle(tmp_path: Path) -> None:
    paths = _setup_fake_engines(tmp_path)
    app = create_app(paths)
    with TestClient(app, base_url="http://127.0.0.1:8787") as client:
        home = client.get("/")
        assert home.status_code == 200
        assert "GeminiClearFrame" in home.text

        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["engines"]["image"]["installed"] is True

        # Create completed image job
        raw_png = b"\x89PNG\r\n\x1a\npayload"
        resp = client.post(
            "/api/jobs",
            files={"file": ("photo.png", raw_png, "image/png")},
            data={"options": json.dumps({"threshold": 0.25})},
        )
        assert resp.status_code == 202
        job_id = resp.json()["id"]

        detail = None
        for _ in range(40):
            detail = client.get(f"/api/jobs/{job_id}").json()
            if detail["status"] in {"completed", "skipped", "failed"}:
                break
            time.sleep(0.05)

        assert detail is not None
        assert detail["status"] == "completed"
        assert detail["has_output"] is True

        # SSE replay
        sse = client.get(f"/api/jobs/{job_id}/events?since_seq=0")
        assert sse.status_code == 200
        assert "event: job_event" in sse.text
        assert "event: done" in sse.text

        # Original untouched, output updated
        inp_dl = client.get(f"/api/jobs/{job_id}/input")
        assert inp_dl.content == raw_png
        out_dl = client.get(f"/api/jobs/{job_id}/output?download=1")
        assert out_dl.status_code == 200
        assert out_dl.content == raw_png + b"CLEAN"
        assert "geminiclearframe_photo.png" in out_dl.headers["content-disposition"]

        # Create skipped video job then retry
        vid_resp = client.post(
            "/api/jobs",
            files={"file": ("clip.mp4", b"\x00\x00\x00\x18ftypisomclip", "video/mp4")},
            data={"options": json.dumps({"legacy": True})},
        )
        assert vid_resp.status_code == 202
        vid_id = vid_resp.json()["id"]
        for _ in range(40):
            vdetail = client.get(f"/api/jobs/{vid_id}").json()
            if vdetail["status"] == "skipped":
                break
            time.sleep(0.05)
        assert vdetail["status"] == "skipped"

        # History query + stats
        hist = client.get("/api/jobs?search=photo").json()
        assert hist["total"] == 1
        assert hist["stats"]["succeeded"] == 1
        assert hist["stats"]["skipped"] == 1

        # Metadata inspection & update on completed output
        meta_resp = client.get(f"/api/jobs/{job_id}/metadata")
        assert meta_resp.status_code == 200
        assert "input_metadata" in meta_resp.json()

        # Settings persistence
        post_set = client.post("/api/settings", json={"image": {"threshold": 0.4}})
        assert post_set.status_code == 200
        assert client.get("/api/settings").json()["settings"]["image"]["threshold"] == 0.4

        # Delete job cleans directory
        deleted = client.delete(f"/api/jobs/{job_id}")
        assert deleted.status_code == 200
        assert client.get(f"/api/jobs/{job_id}").status_code == 404
        assert not (paths.jobs_dir / job_id).exists()


def test_job_manager_recovers_stale_jobs_on_startup(tmp_path: Path) -> None:
    from clearframe.jobs import JobManager

    paths = _setup_fake_engines(tmp_path)
    mgr1 = JobManager(paths)
    in_file = paths.jobs_dir / "stale-job" / "input.png"
    in_file.parent.mkdir(parents=True, exist_ok=True)
    in_file.write_bytes(b"\x89PNG\r\n\x1a\npayload")
    mgr1.create_job(
        job_id="stale-job",
        filename="stale.png",
        media_type="image",
        ext=".png",
        size_bytes=15,
        sha256="abc123",
        options={"mode": "watermark"},
        input_path=in_file,
        auto_start=False,
    )
    mgr1.shutdown()

    # Re-opening JobManager simulates a server restart: stale queued/running jobs become failed
    mgr2 = JobManager(paths)
    recovered = mgr2.get_job("stale-job")
    assert recovered is not None
    assert recovered["status"] == "failed"
    assert "Interrupted by server shutdown" in str(recovered["error_message"])
    mgr2.shutdown()
