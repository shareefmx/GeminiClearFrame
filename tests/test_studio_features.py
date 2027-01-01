from __future__ import annotations

import io
import json
import shutil
import struct
import subprocess
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from clearframe import cli
from clearframe.config import AppPaths
from clearframe.engines import EngineError, resolve_platform_asset
from clearframe.media_editor import (
    build_ffmpeg_edit_command,
    edit_image,
    edit_video,
    probe_media,
)
from clearframe.metadata import inspect_media_provenance, strip_selective_metadata
from clearframe.server import create_app
from clearframe.watermark.detector import detect_image_watermark, make_sparkle_alpha_template
from clearframe.watermark.pipeline import restore_image_modular


def _setup_fake_engines(tmp_path: Path, slow_mode: bool = False) -> AppPaths:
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
        sleep_line = "import time; time.sleep(2.5)\n" if slow_mode else ""
        exe.write_text(
            "#!/usr/bin/env python3\n"
            "import pathlib, shutil, sys\n"
            f"{sleep_line}"
            "args = sys.argv[1:]\n"
            "inp = pathlib.Path(args[args.index('-i') + 1])\n"
            "out = pathlib.Path(args[args.index('-o') + 1])\n"
            "shutil.copy2(inp, out)\n"
            "print('[OK] done (85% confidence)')\n"
            "sys.exit(0)\n",
            encoding="utf-8",
        )
        exe.chmod(0o755)
        (d / ".installed.json").write_text(
            json.dumps({"version": spec.version, "archive_sha256": spec.sha256}),
            encoding="utf-8",
        )
    return paths


def _make_sparkle_test_image(path: Path, with_mark: bool = True) -> None:
    img = Image.new("RGB", (512, 512), (44, 72, 118))
    if with_mark:
        alpha_tpl = make_sparkle_alpha_template(48, peak_alpha=0.52)
        ox, oy = 512 - 32 - 48, 512 - 32 - 48
        for y in range(48):
            for x in range(48):
                a = float(alpha_tpl[y][x])
                if a > 0.0:
                    r, g, b = img.getpixel((ox + x, oy + y))
                    nr = min(255, int(round(a * 255.0 + (1.0 - a) * r)))
                    ng = min(255, int(round(a * 255.0 + (1.0 - a) * g)))
                    nb = min(255, int(round(a * 255.0 + (1.0 - a) * b)))
                    img.putpixel((ox + x, oy + y), (nr, ng, nb))
    img.save(path, format="PNG")


def test_modular_watermark_detect_reverse_alpha_and_low_confidence_skip(tmp_path: Path) -> None:
    marked = tmp_path / "marked.png"
    clean = tmp_path / "clean.png"
    _make_sparkle_test_image(marked, with_mark=True)
    _make_sparkle_test_image(clean, with_mark=False)

    det_ok = detect_image_watermark(marked, threshold=0.25)
    assert det_ok.detected is True
    assert det_ok.confidence >= 0.45
    assert det_ok.region is not None

    restored_out = tmp_path / "restored_ra.png"
    status, _det, rest_info = restore_image_modular(
        marked,
        restored_out,
        method="reverse_alpha",
        threshold=0.25,
    )
    assert status == "completed"
    assert restored_out.is_file()
    assert rest_info is not None
    assert rest_info.validated is True
    # Check center pixel of restored corner returned close to original (44, 72, 118)
    with Image.open(restored_out) as out_img:
        cx = det_ok.region[0] + det_ok.region[2] // 2
        cy = det_ok.region[1] + det_ok.region[3] // 2
        pr, pg, pb = out_img.getpixel((cx, cy))
        assert abs(pr - 44) < 35
        assert abs(pg - 72) < 35
        assert abs(pb - 118) < 35

    # Telea & NS inpainting paths
    for method in ("inpaint_telea", "inpaint_ns"):
        inp_out = tmp_path / f"{method}.png"
        st, _, _ = restore_image_modular(marked, inp_out, method=method, threshold=0.25)
        assert st == "completed"
        assert inp_out.is_file()

    # Low-confidence clean image must NOT be altered
    det_clean = detect_image_watermark(clean, threshold=0.25)
    assert det_clean.detected is False
    assert det_clean.inconclusive_reason is not None

    skipped_out = tmp_path / "should_not_exist.png"
    st_skip, _, _ = restore_image_modular(clean, skipped_out, method="reverse_alpha", force=False)
    assert st_skip == "skipped"
    assert not skipped_out.exists()

    # Sample image in assets/
    sample_asset = Path(__file__).resolve().parents[1] / "assets" / "image-before.jpg"
    if sample_asset.is_file():
        sample_det = detect_image_watermark(sample_asset, threshold=0.25)
        assert sample_det.detected is True


def test_c2pa_detection_and_selective_privacy_controls(tmp_path: Path) -> None:
    # Build JPEG with APP11 JUMBF C2PA box + GPS/Camera EXIF
    raw_buf = io.BytesIO()
    img = Image.new("RGB", (96, 96), (60, 80, 100))
    exif = Image.Exif()
    exif[0x010F] = "Canon"
    exif[0x0110] = "EOS R5"
    exif[0x013B] = "Shareef Photographer"
    img.save(raw_buf, format="JPEG", exif=exif)
    jpeg_bytes = raw_buf.getvalue()

    c2pa_payload = b"JP\x00\x00c2pa.claim\x00c2pa.actions\x00Google Gemini"
    app11_seg = b"\xff\xeb" + struct.pack(">H", len(c2pa_payload) + 2) + c2pa_payload
    c2pa_jpeg = tmp_path / "c2pa_sample.jpg"
    c2pa_jpeg.write_bytes(jpeg_bytes[:2] + app11_seg + jpeg_bytes[2:])

    prov = inspect_media_provenance(c2pa_jpeg, "image", include_visible_scan=False)
    assert prov["c2pa"]["present"] is True
    assert prov["exif"]["EXIF:Make"] == "Canon"
    assert prov["privacy_summary"]["has_camera_details"] is True
    assert len(prov["disclaimers"]) >= 3

    # Stripping without C2PA confirmation must raise EngineError
    with pytest.raises(EngineError, match="C2PA Content Credentials"):
        strip_selective_metadata(
            c2pa_jpeg,
            "image",
            {"strip_camera_details": True, "confirm_c2pa_invalidation": False},
        )

    # Stripping WITH explicit confirmation succeeds and leaves file intact
    res = strip_selective_metadata(
        c2pa_jpeg,
        "image",
        {
            "strip_camera_details": True,
            "strip_personal": True,
            "strip_c2pa": True,
            "confirm_c2pa_invalidation": True,
        },
    )
    assert res["changed"] is True
    prov_after = inspect_media_provenance(c2pa_jpeg, "image", include_visible_scan=False)
    assert prov_after["c2pa"]["present"] is False
    assert "EXIF:Make" not in prov_after["exif"]

    # PNG caBX chunk detection
    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    png_bytes = png_buf.getvalue()
    cabx_data = b"c2pa\x00c2pa.assertions"
    cabx_chunk = (
        struct.pack(">I", len(cabx_data)) + b"caBX" + cabx_data + struct.pack(">I", 0x12345678)
    )
    c2pa_png = tmp_path / "c2pa.png"
    # Insert before IEND (last 12 bytes)
    c2pa_png.write_bytes(png_bytes[:-12] + cabx_chunk + png_bytes[-12:])
    png_prov = inspect_media_provenance(c2pa_png, "image", include_visible_scan=False)
    assert png_prov["c2pa"]["present"] is True


def test_image_exposure_custom_crop_and_formats(tmp_path: Path) -> None:
    src = tmp_path / "src.png"
    Image.new("RGB", (200, 100), (60, 80, 100)).save(src)

    for fmt in ("jpg", "png", "webp", "bmp"):
        out = tmp_path / f"out.{fmt}"
        res = edit_image(
            src,
            out,
            {
                "exposure": 0.8,
                "crop_x": 0.1,
                "crop_y": 0.1,
                "crop_w": 0.5,
                "crop_h": 0.5,
                "resolution": "480p",
                "output_format": fmt,
            },
        )
        assert res.status == "completed"
        info = probe_media(out, "image")
        assert info["height"] == 480
        assert info["width"] == 960


def test_video_audio_copy_mute_and_codecs(tmp_path: Path) -> None:
    ffmpeg_bin = shutil.which("ffmpeg") or "ffmpeg"
    cmd_copy = build_ffmpeg_edit_command(
        ffmpeg_bin,
        tmp_path / "in.mp4",
        tmp_path / "out.mp4",
        {"resolution": "720p", "speed": 1.0, "preserve_audio": True, "video_codec": "hevc"},
        has_audio=True,
        audio_codec="aac",
    )
    assert "libx265" in cmd_copy
    assert "-c:a" in cmd_copy
    assert cmd_copy[cmd_copy.index("-c:a") + 1] == "copy"

    cmd_mute = build_ffmpeg_edit_command(
        ffmpeg_bin,
        tmp_path / "in.mp4",
        tmp_path / "out.mkv",
        {"resolution": "480p", "preserve_audio": False, "video_codec": "vp9"},
        has_audio=True,
        audio_codec="aac",
    )
    assert "libvpx-vp9" in cmd_mute
    assert "-an" in cmd_mute

    if shutil.which("ffmpeg"):
        src_vid = tmp_path / "portrait.mp4"
        gen = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc=duration=0.8:size=180x320:rate=15",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=0.8",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                str(src_vid),
            ],
            capture_output=True,
            check=False,
        )
        if gen.returncode == 0 and src_vid.is_file():
            out_mov = tmp_path / "portrait_480p.mov"
            res = edit_video(
                src_vid,
                out_mov,
                {"resolution": "480p", "preserve_audio": True, "exposure": 0.4},
            )
            assert res.status == "completed"
            p_info = probe_media(out_mov, "video")
            assert p_info["width"] == 480
            assert p_info["height"] == 854
            assert p_info["has_audio"] is True


def test_batch_staged_cancel_pause_export_and_security(tmp_path: Path) -> None:
    paths = _setup_fake_engines(tmp_path)
    app = create_app(paths)
    img_path = tmp_path / "sample.png"
    _make_sparkle_test_image(img_path, with_mark=True)
    raw_png = img_path.read_bytes()

    with TestClient(app, base_url="http://127.0.0.1:8787") as client:
        # System info + CSRF headers
        sys_info = client.get("/api/system/info").json()
        assert sys_info["tools"]["pillow"]["available"] is True
        assert sys_info["disk"]["total_bytes"] > 0

        health = client.get("/api/health").json()
        csrf = health["csrf_token"]
        assert csrf

        # Cross-site Sec-Fetch-Site and invalid CSRF token rejected
        assert (
            client.post(
                "/api/queue/pause",
                headers={"Sec-Fetch-Site": "cross-site"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/queue/pause",
                headers={"X-CSRF-Token": "wrong-token"},
            ).status_code
            == 403
        )

        # Stage 2 media items via /api/media/upload
        up1 = client.post(
            "/api/media/upload",
            files={"file": ("one.png", raw_png, "image/png")},
            headers={"X-CSRF-Token": csrf},
        )
        up2 = client.post(
            "/api/media/upload",
            files={"file": ("two.png", raw_png, "image/png")},
            headers={"X-CSRF-Token": csrf},
        )
        assert up1.status_code == 201
        assert up2.status_code == 201
        m1 = up1.json()["media_id"]
        m2 = up2.json()["media_id"]
        assert up1.json()["provenance"]["visible_detection"]["detected"] is True

        assert client.get(f"/api/media/{m1}/preview").status_code == 200
        wm_insp = client.post(f"/api/watermark/inspect?media_id={m1}").json()
        assert wm_insp["detection"]["detected"] is True

        # Pause queue, submit batch, cancel first job, resume queue -> second completes
        assert client.post("/api/queue/pause", headers={"X-CSRF-Token": csrf}).status_code == 200
        batch_resp = client.post(
            "/api/batches",
            json={
                "name": "Test Batch",
                "shared_options": {"mode": "edit", "edit": {"resolution": "1k"}},
                "items": [{"media_id": m1}, {"media_id": m2}],
            },
            headers={"X-CSRF-Token": csrf},
        )
        assert batch_resp.status_code == 202
        batch = batch_resp.json()
        assert len(batch["jobs"]) == 2
        j1_id, j2_id = batch["jobs"][0]["id"], batch["jobs"][1]["id"]

        cancelled = client.post(f"/api/jobs/{j1_id}/cancel", headers={"X-CSRF-Token": csrf}).json()
        assert cancelled["status"] == "cancelled"

        assert (
            client.post("/api/queue/resume", headers={"X-CSRF-Token": csrf}).json()["resumed_jobs"]
            >= 1
        )
        for _ in range(40):
            j2 = client.get(f"/api/jobs/{j2_id}").json()
            if j2["status"] == "completed":
                break
            time.sleep(0.05)
        assert j2["status"] == "completed"

        # Batch ZIP export contains completed file
        zip_resp = client.get(f"/api/batches/{batch['id']}/export")
        assert zip_resp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
            names = zf.namelist()
            assert len(names) == 1
            assert "two" in names[0]

        # Cleanup temp/staged storage
        cleaned = client.post("/api/system/cleanup", headers={"X-CSRF-Token": csrf}).json()
        assert cleaned["cleaned"]["staged_items_removed"] == 2


def test_running_job_cancellation_and_safe_cli_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _setup_fake_engines(tmp_path, slow_mode=True)
    monkeypatch.setenv("GEMINICLEARFRAME_DATA_DIR", str(paths.data_dir))
    app = create_app(paths)
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (10, 20, 30)).save(buf, format="PNG")

    with TestClient(app, base_url="http://127.0.0.1:8787") as client:
        resp = client.post(
            "/api/jobs",
            files={"file": ("slow.png", buf.getvalue(), "image/png")},
            data={"options": json.dumps({"mode": "watermark"})},
        )
        assert resp.status_code == 202
        jid = resp.json()["id"]

        for _ in range(30):
            st = client.get(f"/api/jobs/{jid}").json()
            if st["status"] == "running":
                break
            time.sleep(0.05)

        client.post(f"/api/jobs/{jid}/cancel")
        for _ in range(30):
            st = client.get(f"/api/jobs/{jid}").json()
            if st["status"] == "cancelled":
                break
            time.sleep(0.05)
        assert st["status"] == "cancelled"

    # CLI stop must NOT kill an arbitrary PID when port is not GeminiClearFrame
    import os

    paths.pid_path.write_text(json.dumps({"pid": os.getpid(), "port": 19999}), encoding="utf-8")
    assert cli.main(["stop"]) == 0
    assert not paths.pid_path.exists()
