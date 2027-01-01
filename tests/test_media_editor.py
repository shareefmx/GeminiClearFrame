from __future__ import annotations

import io
import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from clearframe.config import AppPaths
from clearframe.engines import resolve_platform_asset
from clearframe.media_editor import (
    build_ffmpeg_edit_command,
    compute_target_size,
    edit_image,
    edit_video,
    has_active_edit_options,
    probe_media,
    resolve_output_ext,
)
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
            "import pathlib, shutil, sys\n"
            "args = sys.argv[1:]\n"
            "inp = pathlib.Path(args[args.index('-i') + 1])\n"
            "out = pathlib.Path(args[args.index('-o') + 1])\n"
            "shutil.copy2(inp, out)\n"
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


@pytest.mark.parametrize(
    ("w", "h", "preset", "even", "expected"),
    [
        (1280, 720, "480p", True, (854, 480)),
        (640, 360, "720p", True, (1280, 720)),
        (1280, 720, "1080p", True, (1920, 1080)),
        (1920, 1080, "2160p", True, (3840, 2160)),
        (1080, 1920, "2160p", True, (2160, 3840)),
        (2000, 2000, "1k", False, (1024, 1024)),
        (2000, 1116, "2k", False, (2048, 1143)),
        (1000, 1500, "4k", False, (2731, 4096)),
        (1000, 1000, "original", False, (1000, 1000)),
    ],
)
def test_compute_target_size_presets(
    w: int, h: int, preset: str, even: bool, expected: tuple[int, int]
) -> None:
    assert compute_target_size(w, h, preset, ensure_even=even) == expected


def test_edit_image_resolutions_clarity_crop_and_formats(tmp_path: Path) -> None:
    src = tmp_path / "src.png"
    img = Image.new("RGBA", (320, 240), (40, 90, 160, 220))
    # Draw some edge contrast so UnsharpMask/clarity exercises real pixel work
    for x in range(80, 240):
        for y in range(60, 180):
            img.putpixel((x, y), (200, 210, 220, 255))
    img.save(src)

    for res_label, expected_h in [("480p", 480), ("720p", 720), ("1080p", 1080), ("2160p", 2160)]:
        out = tmp_path / f"out_{res_label}.png"
        result = edit_image(
            src,
            out,
            {
                "resolution": res_label,
                "clarity_preset": "crisp",
                "aspect_ratio": "16:9",
            },
        )
        assert result.status == "completed"
        info = probe_media(out, "image")
        assert info["height"] == expected_h
        assert info["width"] == round(expected_h * 16 / 9)
        with Image.open(out) as check_img:
            assert check_img.mode == "RGBA"

    # Format conversion + rotate + custom clarity sliders -> JPG
    jpg_out = tmp_path / "converted.jpg"
    res_jpg = edit_image(
        src,
        jpg_out,
        {
            "resolution": "720p",
            "clarity_preset": "custom",
            "clarity": 0.9,
            "sharpness": 1.3,
            "contrast": 1.1,
            "saturation": 1.1,
            "denoise": "light",
            "rotate": 90,
            "flip_h": True,
            "output_format": "jpg",
        },
    )
    assert res_jpg.status == "completed"
    jpg_info = probe_media(jpg_out, "image")
    assert jpg_info["format"] == "JPEG"
    # Rotated 90 deg from 320x240 -> portrait 240x320 -> 720p short edge = 720
    assert jpg_info["width"] == 720
    assert jpg_info["height"] == 960


def test_build_ffmpeg_edit_command_and_validation(tmp_path: Path) -> None:
    cmd = build_ffmpeg_edit_command(
        "/usr/bin/ffmpeg",
        tmp_path / "in.mp4",
        tmp_path / "out.mp4",
        {
            "resolution": "2160p",
            "clarity_preset": "ultra",
            "aspect_ratio": "9:16",
            "rotate": 90,
            "flip_h": True,
            "trim_start": 1.5,
            "trim_end": 6.5,
            "speed": 1.5,
        },
        has_audio=True,
    )
    joined = " ".join(cmd)
    assert "-ss 1.500" in joined
    assert "-t 5.000" in joined
    assert "hflip" in joined
    assert "transpose=1" in joined
    assert "2160" in joined
    assert "unsharp=" in joined
    assert "atempo=1.5000" in joined

    with pytest.raises(ValueError):
        build_ffmpeg_edit_command(
            "ffmpeg",
            tmp_path / "in.mp4",
            tmp_path / "out.mp4",
            {"trim_start": 5.0, "trim_end": 3.0},
        )
    with pytest.raises(ValueError):
        resolve_output_ext("image", ".png", "mp4")


def test_real_ffmpeg_short_video_edit_if_available(tmp_path: Path) -> None:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return

    src_vid = tmp_path / "clip.mp4"
    gen = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=1.0:size=320x180:rate=15",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1.0",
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
    if gen.returncode != 0 or not src_vid.is_file():
        return

    out_vid = tmp_path / "edited_720p.mp4"
    res = edit_video(
        src_vid,
        out_vid,
        {
            "resolution": "720p",
            "clarity_preset": "crisp",
            "trim_start": 0.1,
            "trim_end": 0.7,
            "speed": 1.25,
        },
    )
    assert res.status == "completed"
    info = probe_media(out_vid, "video")
    assert info["width"] == 1280
    assert info["height"] == 720
    assert info["has_audio"] is True


def test_api_edit_mode_watermark_and_edit_and_enhance_endpoint(tmp_path: Path) -> None:
    paths = _setup_fake_engines(tmp_path)
    app = create_app(paths)

    buf = io.BytesIO()
    Image.new("RGB", (320, 180), (30, 80, 140)).save(buf, format="PNG")
    raw_png = buf.getvalue()

    with TestClient(app, base_url="http://127.0.0.1:8787") as client:
        # Health exposes media_tools
        health = client.get("/api/health").json()
        assert health["media_tools"]["pillow"]["available"] is True
        assert "opencv" in health["media_tools"]
        assert "numpy" in health["media_tools"]

        # Reject invalid cross-media format
        bad = client.post(
            "/api/jobs",
            files={"file": ("test.png", raw_png, "image/png")},
            data={"options": json.dumps({"mode": "edit", "edit": {"output_format": "mp4"}})},
        )
        assert bad.status_code == 400

        # Direct edit mode -> 1080p WebP with crisp clarity
        resp = client.post(
            "/api/jobs",
            files={"file": ("sample.png", raw_png, "image/png")},
            data={
                "options": json.dumps(
                    {
                        "mode": "edit",
                        "edit": {
                            "resolution": "1080p",
                            "clarity_preset": "crisp",
                            "output_format": "webp",
                        },
                    }
                )
            },
        )
        assert resp.status_code == 202
        job_id = resp.json()["id"]

        detail = None
        for _ in range(40):
            detail = client.get(f"/api/jobs/{job_id}").json()
            if detail["status"] in {"completed", "failed"}:
                break
            time.sleep(0.05)
        assert detail is not None
        assert detail["status"] == "completed"

        info = client.get(f"/api/jobs/{job_id}/info").json()
        assert info["input"]["width"] == 320
        assert info["output"]["width"] == 1920
        assert info["output"]["height"] == 1080
        assert info["output"]["format"] == "WEBP"

        # Enhance existing job to 2160p (4K)
        enh = client.post(
            f"/api/jobs/{job_id}/enhance",
            json={
                "edit": {"resolution": "2160p", "clarity_preset": "ultra", "output_format": "png"}
            },
        )
        assert enh.status_code == 202
        enh_id = enh.json()["id"]
        for _ in range(200):
            edetail = client.get(f"/api/jobs/{enh_id}").json()
            if edetail["status"] in {"completed", "failed"}:
                break
            time.sleep(0.05)
        assert edetail["status"] == "completed"
        enh_info = client.get(f"/api/jobs/{enh_id}/info").json()
        assert enh_info["output"]["width"] == 3840
        assert enh_info["output"]["height"] == 2160

        # Watermark + Edit pipeline mode
        combo = client.post(
            "/api/jobs",
            files={"file": ("wm.png", raw_png, "image/png")},
            data={
                "options": json.dumps(
                    {
                        "mode": "watermark_and_edit",
                        "edit": {"resolution": "480p", "clarity_preset": "natural"},
                    }
                )
            },
        )
        assert combo.status_code == 202
        combo_id = combo.json()["id"]
        for _ in range(40):
            cdetail = client.get(f"/api/jobs/{combo_id}").json()
            if cdetail["status"] in {"completed", "failed"}:
                break
            time.sleep(0.05)
        assert cdetail["status"] == "completed"
        cinfo = client.get(f"/api/jobs/{combo_id}/info").json()
        assert cinfo["output"]["height"] == 480


def test_edit_image_opencv_clarity_presets(tmp_path: Path) -> None:
    from PIL import Image, ImageChops

    from clearframe.media_editor import edit_image, get_media_tools_status

    status = get_media_tools_status()
    assert status["pillow"]["available"] is True
    assert status["opencv"]["available"] is True
    assert status["numpy"]["available"] is True

    src = tmp_path / "noisy.png"
    img = Image.new("RGB", (160, 120), (45, 70, 95))
    for x in range(20, 140):
        for y in range(20, 100):
            val = 180 if (x // 8 + y // 8) % 2 == 0 else 60
            img.putpixel((x, y), (val, max(20, val - 20), 90))
    img.save(src)

    plain_out = tmp_path / "plain.png"
    vivid_out = tmp_path / "vivid.png"
    logs: list[str] = []

    res_plain = edit_image(src, plain_out, {"resolution": "720p", "clarity_preset": "off"})
    res_vivid = edit_image(
        src,
        vivid_out,
        {"resolution": "720p", "clarity_preset": "vivid"},
        on_log=lambda _lvl, msg, _pct: logs.append(msg),
    )

    assert res_plain.status == "completed"
    assert res_vivid.status == "completed"
    assert any("OpenCV edge-preserving" in m for m in logs)

    with Image.open(plain_out) as a, Image.open(vivid_out) as b:
        assert a.size == (960, 720)
        assert b.size == (960, 720)
        diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
        assert diff.getbbox() is not None


def test_build_ffmpeg_edit_command_cas_and_autotone(tmp_path: Path) -> None:
    import shutil

    from clearframe.media_editor import _ffmpeg_supports_cas, build_ffmpeg_edit_command

    ffmpeg_bin = shutil.which("ffmpeg") or "ffmpeg"
    src = tmp_path / "clip.mp4"
    out = tmp_path / "clip_vivid.mp4"
    cmd = build_ffmpeg_edit_command(
        ffmpeg_bin,
        src,
        out,
        {"resolution": "1080p", "clarity_preset": "vivid"},
        has_audio=True,
    )
    vf = cmd[cmd.index("-vf") + 1]
    assert "hqdn3d=1.5:1.5:4:4" in vf
    assert "gamma=0.96" in vf
    assert "unsharp=5:5:" in vf
    if _ffmpeg_supports_cas(ffmpeg_bin):
        assert "cas=strength=" in vf


def test_has_active_edit_options() -> None:
    assert has_active_edit_options({}) is False
    assert has_active_edit_options({"resolution": "original", "clarity_preset": "off"}) is False
    assert has_active_edit_options({"resolution": "1080p"}) is True
    assert has_active_edit_options({"clarity_preset": "natural"}) is True
    assert has_active_edit_options({"trim_end": 5.0}) is True


def test_opencv_detail_enhance_preserves_rgb_channels(tmp_path: Path) -> None:
    src = tmp_path / "red_blue.png"
    # Left half pure red, right half pure blue -> detailEnhance must never swap R/B channels
    img = Image.new("RGB", (64, 64), (220, 20, 20))
    for x in range(32, 64):
        for y in range(64):
            img.putpixel((x, y), (20, 20, 220))
    img.save(src)

    out = tmp_path / "out_vivid.png"
    res = edit_image(src, out, {"resolution": "original", "clarity_preset": "vivid"})
    assert res.status == "completed"
    with Image.open(out) as check:
        left_px = check.getpixel((10, 32))
        right_px = check.getpixel((54, 32))
        assert left_px[0] > left_px[2] + 80
        assert right_px[2] > right_px[0] + 80


def test_edit_video_silent_speed_and_trim_past_duration(tmp_path: Path) -> None:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return

    silent_vid = tmp_path / "silent.mp4"
    gen = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=1.0:size=320x180:rate=15",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(silent_vid),
        ],
        capture_output=True,
        check=False,
    )
    if gen.returncode != 0 or not silent_vid.is_file():
        return

    # Silent video with speed != 1.0 must succeed without failing on missing audio stream
    out_fast = tmp_path / "silent_fast.mp4"
    ok_res = edit_video(silent_vid, out_fast, {"speed": 1.5, "clarity_preset": "vivid"})
    assert ok_res.status == "completed"
    assert out_fast.is_file()

    # trim_start beyond video duration returns a clear failed result
    bad_res = edit_video(silent_vid, tmp_path / "bad_trim.mp4", {"trim_start": 5.0})
    assert bad_res.status == "failed"
    assert "exceeds video duration" in bad_res.message
