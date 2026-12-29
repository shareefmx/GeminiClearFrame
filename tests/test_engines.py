from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import httpx
import pytest
from PIL import Image

from clearframe.config import AppPaths
from clearframe.engines import (
    EngineError,
    _copy_jpeg_app_segments,
    _safe_extract_zip,
    apply_custom_metadata,
    build_image_command,
    build_video_command,
    install_engine,
    read_media_metadata,
    resolve_platform_asset,
    run_engine,
)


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


def test_build_image_command_with_all_options(tmp_path: Path) -> None:
    cmd = build_image_command(
        Path("/usr/bin/gwt"),
        tmp_path / "in.png",
        tmp_path / "out.png",
        {
            "denoise": "ai",
            "sigma": 35,
            "strength": 110,
            "threshold": 0.3,
            "force": True,
            "legacy": True,
        },
    )
    assert cmd == [
        "/usr/bin/gwt",
        "-i",
        str(tmp_path / "in.png"),
        "-o",
        str(tmp_path / "out.png"),
        "--no-banner",
        "--denoise",
        "ai",
        "--sigma",
        "35",
        "--strength",
        "110",
        "--threshold",
        "0.3",
        "--force",
        "--legacy",
    ]


def test_build_video_command_and_validation(tmp_path: Path) -> None:
    cmd = build_video_command(
        Path("/usr/bin/veo"),
        tmp_path / "in.mp4",
        tmp_path / "out.mp4",
        {
            "legacy": True,
            "ml": True,
            "cpu": True,
            "sigma": 20,
            "variant": "720p-1",
            "region": "1221,656,22,22",
            "veo_alpha": 0.85,
        },
    )
    assert cmd == [
        "/usr/bin/veo",
        "-i",
        str(tmp_path / "in.mp4"),
        "-o",
        str(tmp_path / "out.mp4"),
        "--no-banner",
        "--legacy",
        "--ml",
        "--cpu",
        "--sigma",
        "20",
        "--variant",
        "720p-1",
        "--region",
        "1221,656,22,22",
        "--veo-alpha",
        "0.85",
    ]

    with pytest.raises(ValueError):
        build_video_command(Path("v"), Path("i"), Path("o"), {"region": "bad;rm -rf /"})
    with pytest.raises(ValueError):
        build_video_command(Path("v"), Path("i"), Path("o"), {"veo_alpha": 9.0})
    with pytest.raises(ValueError):
        build_image_command(Path("g"), Path("i"), Path("o"), {"denoise": "evil"})


def test_run_engine_exit_codes_0_1_2(tmp_path: Path) -> None:
    paths = _temp_paths(tmp_path)
    spec = resolve_platform_asset("image")
    eng_dir = paths.engines_dir / "image"
    eng_dir.mkdir(parents=True, exist_ok=True)
    fake_exe = eng_dir / spec.executable

    fake_exe.write_text(
        "#!/usr/bin/env python3\n"
        "import pathlib, sys\n"
        "args = sys.argv[1:]\n"
        "out = pathlib.Path(args[args.index('-o') + 1])\n"
        "if '--force' in args:\n"
        "    out.write_bytes(b'clean-image')\n"
        "    print('[OK] done')\n"
        "    sys.exit(0)\n"
        "if '--legacy' in args:\n"
        "    print('[ERROR] broken')\n"
        "    sys.exit(2)\n"
        "print('[SKIP] No watermark detected')\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    fake_exe.chmod(0o755)
    (eng_dir / ".installed.json").write_text(
        json.dumps({"version": spec.version, "archive_sha256": spec.sha256}),
        encoding="utf-8",
    )

    in_file = tmp_path / "sample.png"
    in_file.write_bytes(b"\x89PNG\r\n\x1a\nfake")

    res_ok = run_engine("image", in_file, tmp_path / "out_ok.png", {"force": True}, paths=paths)
    assert res_ok.status == "completed"
    assert res_ok.exit_code == 0
    assert (tmp_path / "out_ok.png").is_file()

    res_skip = run_engine("image", in_file, tmp_path / "out_skip.png", {}, paths=paths)
    assert res_skip.status == "skipped"
    assert res_skip.exit_code == 1
    assert not (tmp_path / "out_skip.png").exists()

    res_fail = run_engine(
        "image", in_file, tmp_path / "out_fail.png", {"legacy": True}, paths=paths
    )
    assert res_fail.status == "failed"
    assert res_fail.exit_code == 2


def test_install_engine_rejects_bad_sha256_and_zip_slip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _temp_paths(tmp_path)

    class _FakeResp:
        def __init__(self, payload: bytes) -> None:
            self._payload = payload

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *_a: object) -> None:
            return None

        def raise_for_status(self) -> None:
            return None

        def iter_bytes(self, chunk_size: int = 1024):
            yield self._payload

    monkeypatch.setattr(httpx, "stream", lambda *_a, **_kw: _FakeResp(b"corrupted-zip"))
    with pytest.raises(EngineError, match="SHA-256 verification failed"):
        install_engine("image", paths=paths, force=True)

    evil_zip = tmp_path / "evil.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../escape.txt", b"bad")
    evil_zip.write_bytes(buf.getvalue())
    with pytest.raises(EngineError, match="Unsafe archive entry path"):
        _safe_extract_zip(evil_zip, tmp_path / "dest", "GeminiWatermarkTool")


def test_copy_jpeg_app_segments_preserves_exif(tmp_path: Path) -> None:
    src = tmp_path / "src.jpg"
    dst = tmp_path / "dst.jpg"

    img = Image.new("RGB", (64, 64), (20, 40, 60))
    exif = Image.Exif()
    exif[0x010F] = "CameraMake"
    exif[0x013B] = "ShareefM"
    img.save(src, exif=exif)
    img.save(dst)

    assert _copy_jpeg_app_segments(src, dst) is True
    reloaded = Image.open(dst).getexif()
    assert reloaded.get(0x010F) == "CameraMake"
    assert reloaded.get(0x013B) == "ShareefM"


def test_sha256_manifest_consistency() -> None:
    spec = resolve_platform_asset("image", "darwin", "arm64")
    assert len(spec.sha256) == 64
    assert hashlib.sha256(b"x").hexdigest() != spec.sha256


def test_apply_custom_metadata_sanitizes_and_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shutil
    import subprocess

    out = tmp_path / "out.jpg"
    Image.new("RGB", (64, 64), (10, 20, 30)).save(out)

    captured: dict[str, object] = {}

    def _fake_run(cmd, input="", **_kwargs):
        captured["cmd"] = cmd
        captured["input"] = input
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/exiftool")
    monkeypatch.setattr(subprocess, "run", _fake_run)
    ok = apply_custom_metadata(
        out,
        "image",
        {"title": "Sunset\nEdit", "author": "Shareef", "copyright": "© 2026"},
    )
    assert ok is True
    assert captured["cmd"] == ["/usr/bin/exiftool", "-overwrite_original", "-q", "-@", "-"]
    stdin_text = str(captured["input"])
    assert "-XMP:Title=Sunset Edit" in stdin_text
    assert "-EXIF:Artist=Shareef" in stdin_text
    assert "-EXIF:Copyright=© 2026" in stdin_text
    assert "\nEdit\n" not in stdin_text


def test_real_exiftool_roundtrip_if_available(tmp_path: Path) -> None:
    import shutil

    if not shutil.which("exiftool"):
        return
    out = tmp_path / "real.jpg"
    Image.new("RGB", (64, 64), (10, 20, 30)).save(out)
    assert apply_custom_metadata(out, "image", {"author": "Shareef M", "title": "Studio"}) is True
    meta = read_media_metadata(out)
    assert meta.get("EXIF:Artist") == "Shareef M"
    assert meta.get("XMP:Title") == "Studio"


def test_video_extended_flags_ansi_strip_and_auto_fallback(tmp_path: Path) -> None:
    from clearframe.engines import _has_matched_frames, _strip_ansi

    assert _strip_ansi("\x1b[38;2;128;128;128m[SKIP]\x1b[0m text") == "[SKIP] text"
    assert _has_matched_frames(["[OK] clip.mp4 [Gemini-3.5 1280x720 0/8 frames (8 skip)]"]) is False
    assert _has_matched_frames(["[OK] clip.mp4 [Gemini-3.5 1280x720 8/8 frames]"]) is True

    cmd = build_video_command(
        Path("/usr/bin/veo"),
        tmp_path / "in.mp4",
        tmp_path / "out.mp4",
        {
            "mark": "veo",
            "threshold": 0.15,
            "denoise": "ai",
            "strength": 100,
            "region": "br:auto",
            "fallback_region": "br:10,10,48,48",
            "snap": True,
            "snap_threshold": 0.5,
            "force": True,
        },
    )
    assert "--mark" in cmd and "veo" in cmd
    assert "--threshold" in cmd and "0.15" in cmd
    assert "--denoise" in cmd and "ai" in cmd
    assert "--region" in cmd and "br:auto" in cmd
    assert "--fallback-region" in cmd
    assert "--snap" in cmd and "--snap-threshold" in cmd
    assert "--force" in cmd

    # Verify auto_fallback rescues when primary skips and snap matches >0 frames
    paths = _temp_paths(tmp_path)
    spec = resolve_platform_asset("video")
    vid_dir = paths.engines_dir / "video"
    vid_dir.mkdir(parents=True, exist_ok=True)
    fake_exe = vid_dir / spec.executable
    fake_exe.write_text(
        "#!/usr/bin/env python3\n"
        "import pathlib, sys\n"
        "args = sys.argv[1:]\n"
        "out = pathlib.Path(args[args.index('-o') + 1])\n"
        "if '--snap' in args:\n"
        "    out.write_bytes(b'cleaned-via-snap')\n"
        "    print('[OK] in.mp4 [Gemini-3.5 1280x720 12/12 frames]')\n"
        "    sys.exit(0)\n"
        "print('\\x1b[38;2;255;255;0m[SKIP]\\x1b[0m no mark in auto')\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    fake_exe.chmod(0o755)
    (vid_dir / ".installed.json").write_text(
        json.dumps({"version": spec.version, "archive_sha256": spec.sha256}),
        encoding="utf-8",
    )

    in_vid = tmp_path / "video.mp4"
    in_vid.write_bytes(b"\x00\x00\x00\x18ftypisomclip")
    out_vid = tmp_path / "out_video.mp4"
    logs: list[str] = []
    res = run_engine(
        "video",
        in_vid,
        out_vid,
        {"auto_fallback": True},
        paths=paths,
        on_log=lambda _lvl, msg, _pct: logs.append(msg),
    )
    assert res.status == "completed"
    assert out_vid.read_bytes() == b"cleaned-via-snap"
    assert all("\x1b[" not in ln for ln in logs)

    # Verify 0/N frames matched during fallback is rejected as skipped (no false positive)
    fake_exe.write_text(
        "#!/usr/bin/env python3\n"
        "import pathlib, sys\n"
        "args = sys.argv[1:]\n"
        "out = pathlib.Path(args[args.index('-o') + 1])\n"
        "if '--snap' in args or '--variant' in args:\n"
        "    out.write_bytes(b'untouched')\n"
        "    print('[OK] in.mp4 [Gemini-3.5 1280x720 0/8 frames (8 skip)]')\n"
        "    sys.exit(0)\n"
        "print('[SKIP] no mark')\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    out_noop = tmp_path / "out_noop.mp4"
    res_skip = run_engine("video", in_vid, out_noop, {"auto_fallback": True}, paths=paths)
    assert res_skip.status == "skipped"
    assert not out_noop.exists()


def test_detect_video_diamond_region_on_synthetic_clip(tmp_path: Path) -> None:
    import shutil
    import subprocess

    from clearframe.engines import detect_video_diamond_region

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return

    # Build a synthetic moving 640x360 video with a static 48x48 diamond at (480, 220)
    mask = Image.new("L", (48, 48), 0)
    half = 23.5
    for yy in range(48):
        ny = abs((yy - half) / half)
        for xx in range(48):
            nx = abs((xx - half) / half)
            if (nx**0.52) + (ny**0.52) <= 1.0:
                mask.putpixel((xx, yy), 110)

    frames_dir = tmp_path / "frames"
    frames_dir.mkdir()
    for idx in range(6):
        bg = Image.new("RGB", (640, 360), (40 + idx * 15, 70, 110 - idx * 8))
        # Moving stripe so background varies
        for x in range(idx * 80, min(640, idx * 80 + 120)):
            for y in range(200, 360):
                bg.putpixel((x, y), (90, 120, 140))
        bg.paste((255, 255, 255), (480, 220), mask=mask)
        bg.save(frames_dir / f"f_{idx:02d}.png")

    wm_vid = tmp_path / "wm_test.mp4"
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-framerate",
            "2",
            "-i",
            str(frames_dir / "f_%02d.png"),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(wm_vid),
        ],
        capture_output=True,
        check=True,
    )
    region = detect_video_diamond_region(wm_vid)
    assert region is not None
    rx, ry, rw, rh = [int(v) for v in region.split(",")]
    assert abs(rx - 480) <= 10
    assert abs(ry - 220) <= 10
    assert 32 <= rw <= 64
    assert rw == rh

    # Clean moving video without watermark must return None
    clean_dir = tmp_path / "clean_frames"
    clean_dir.mkdir()
    for idx in range(6):
        bg = Image.new("RGB", (640, 360), (40 + idx * 15, 70, 110 - idx * 8))
        bg.save(clean_dir / f"f_{idx:02d}.png")
    clean_vid = tmp_path / "clean_test.mp4"
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-framerate",
            "2",
            "-i",
            str(clean_dir / "f_%02d.png"),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(clean_vid),
        ],
        capture_output=True,
        check=True,
    )
    assert detect_video_diamond_region(clean_vid) is None
