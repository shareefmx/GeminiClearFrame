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
