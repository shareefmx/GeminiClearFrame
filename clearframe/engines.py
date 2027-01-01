from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from clearframe.config import SUBPROCESS_TIMEOUT_IMAGE, SUBPROCESS_TIMEOUT_VIDEO, AppPaths

LogCallback = Callable[[str, str, int | None], None]

_DENOISE_MODES = {"ai", "ns", "telea", "soft", "off"}
_VIDEO_VARIANTS = {"auto", "720p-1", "720p-2"}
_VIDEO_MARKS = {"auto", "diamond", "veo"}
_REGION_RE = re.compile(r"^(?:\d+,\d+,\d+,\d+|br:auto|br:(?:\d+,\d+|auto),\d+,\d+)$")
_PROGRESS_RE = re.compile(r"(\d{1,3})%\s*\((\d+)/(\d+)\)")
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_MATCHED_FRAMES_RE = re.compile(r"(\d+)/(\d+)\s+frames")
_DETECT_SCORES_RE = re.compile(
    r"spatial=([-0-9.]+),\s*grad=([-0-9.]+),\s*var=([-0-9.]+)\s*->\s*conf=([-0-9.]+)"
)
_REMOVING_RE = re.compile(
    r"Removing watermark at \((\d+),\s*(\d+)\) with (\d+x\d+) alpha map "
    r"\(size:\s*([^,]+),\s*variant:\s*([^)]+)\)"
)
_CONF_PCT_RE = re.compile(r"\((\d+)%\s+confidence\)")


class EngineError(RuntimeError):
    """Raised when engine discovery, download, verification, or invocation fails."""


@dataclass(frozen=True)
class PlatformAsset:
    engine: str
    version: str
    asset: str
    url: str
    sha256: str
    executable: str


@dataclass(frozen=True)
class EngineResult:
    status: str  # "completed" | "skipped" | "failed" | "cancelled"
    exit_code: int
    message: str
    metadata_preserved: bool = False
    evidence: dict[str, Any] | None = None


def get_manifest_path() -> Path:
    pkg_path = Path(__file__).resolve().parent / "engines.json"
    if pkg_path.exists():
        return pkg_path
    root_path = Path(__file__).resolve().parents[1] / "engines.json"
    if root_path.exists():
        return root_path
    raise EngineError("engines.json manifest was not found.")


def load_manifest() -> dict[str, Any]:
    path = get_manifest_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EngineError(f"Failed to read engines.json: {exc}") from exc
    if not isinstance(data, dict) or "engines" not in data:
        raise EngineError("Invalid engines.json format.")
    return data


def detect_platform() -> tuple[str, str]:
    raw_sys = platform.system().lower()
    if raw_sys == "darwin":
        os_key = "darwin"
    elif raw_sys == "windows":
        os_key = "windows"
    elif raw_sys == "linux":
        os_key = "linux"
    else:
        os_key = raw_sys

    raw_arch = platform.machine().lower()
    if raw_arch in {"amd64", "x86_64", "x64"}:
        arch_key = "x86_64"
    elif raw_arch in {"arm64", "aarch64"}:
        arch_key = "arm64"
    else:
        arch_key = raw_arch
    return os_key, arch_key


def resolve_platform_asset(
    engine: str,
    os_key: str | None = None,
    arch_key: str | None = None,
) -> PlatformAsset:
    manifest = load_manifest()
    engines_map = manifest.get("engines", {})
    if engine not in engines_map:
        raise EngineError(f"Unknown engine '{engine}'.")
    entry = engines_map[engine]
    detected_os, detected_arch = detect_platform()
    target_os = os_key or detected_os
    target_arch = arch_key or detected_arch
    platforms = entry.get("platforms", {})
    if target_os not in platforms:
        raise EngineError(
            f"Unsupported OS '{target_os}' for {engine} engine. Supported: {', '.join(platforms)}."
        )
    spec = platforms[target_os]
    allowed_arches = spec.get("arches", [])
    if allowed_arches and target_arch not in allowed_arches:
        raise EngineError(
            f"Unsupported architecture '{target_arch}' on {target_os} for {engine} engine."
        )
    return PlatformAsset(
        engine=engine,
        version=str(entry["version"]),
        asset=str(spec["asset"]),
        url=str(spec["url"]),
        sha256=str(spec["sha256"]).lower(),
        executable=str(spec["executable"]),
    )


def compute_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().lower()


def _install_meta_path(paths: AppPaths, engine: str) -> Path:
    return paths.engines_dir / engine / ".installed.json"


def get_installed_executable(engine: str, paths: AppPaths | None = None) -> Path | None:
    resolved = paths or AppPaths.resolve()
    spec = resolve_platform_asset(engine)
    exe_path = resolved.engines_dir / engine / spec.executable
    meta_path = _install_meta_path(resolved, engine)
    if not exe_path.is_file() or not meta_path.is_file():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("version") != spec.version or meta.get("archive_sha256") != spec.sha256:
            return None
    except (OSError, json.JSONDecodeError):
        return None
    return exe_path


def get_engines_status(paths: AppPaths | None = None) -> dict[str, dict[str, Any]]:
    resolved = paths or AppPaths.resolve()
    os_key, arch_key = detect_platform()
    status: dict[str, dict[str, Any]] = {}
    for name in ("image", "video"):
        try:
            spec = resolve_platform_asset(name, os_key, arch_key)
            exe = get_installed_executable(name, resolved)
            meta: dict[str, Any] = {}
            meta_file = _install_meta_path(resolved, name)
            if meta_file.is_file():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    meta = {}
            status[name] = {
                "installed": exe is not None,
                "version": spec.version,
                "asset": spec.asset,
                "sha256": spec.sha256,
                "executable": exe.name if exe else spec.executable,
                "installed_at": meta.get("installed_at"),
                "supported": True,
                "platform": f"{os_key}/{arch_key}",
            }
        except EngineError as exc:
            status[name] = {
                "installed": False,
                "version": None,
                "asset": None,
                "sha256": None,
                "executable": None,
                "installed_at": None,
                "supported": False,
                "error": str(exc),
                "platform": f"{os_key}/{arch_key}",
            }
    return status


def _safe_extract_zip(archive_path: Path, dest_dir: Path, expected_exe: str) -> Path:
    dest_root = dest_dir.resolve()
    found: Path | None = None
    with zipfile.ZipFile(archive_path, "r") as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            member_path = Path(member.filename)
            if member_path.is_absolute() or ".." in member_path.parts:
                raise EngineError(f"Unsafe archive entry path: {member.filename}")
            target = (dest_root / member.filename).resolve()
            if not target.is_relative_to(dest_root):
                raise EngineError(f"Archive path escapes target folder: {member.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member, "r") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            if target.name == expected_exe or target.name.lower() == expected_exe.lower():
                found = target
    if found is None:
        raise EngineError(f"Archive did not contain expected binary '{expected_exe}'.")
    return found


def install_engine(
    engine: str,
    paths: AppPaths | None = None,
    force: bool = False,
    progress_cb: Callable[[str], None] | None = None,
) -> Path:
    resolved = paths or AppPaths.resolve()
    spec = resolve_platform_asset(engine)
    if not force:
        existing = get_installed_executable(engine, resolved)
        if existing is not None:
            return existing

    target_dir = resolved.engines_dir / engine
    if progress_cb:
        progress_cb(f"Downloading {spec.asset} ({spec.version})...")

    with tempfile.TemporaryDirectory(prefix="clearframe_dl_") as tmp:
        tmp_dir = Path(tmp)
        zip_path = tmp_dir / spec.asset
        extract_dir = tmp_dir / "extracted"
        extract_dir.mkdir(parents=True, exist_ok=True)

        digest = hashlib.sha256()
        try:
            with httpx.stream("GET", spec.url, follow_redirects=True, timeout=180.0) as resp:
                resp.raise_for_status()
                with zip_path.open("wb") as fh:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                        fh.write(chunk)
                        digest.update(chunk)
        except httpx.HTTPError as exc:
            raise EngineError(f"Failed to download {spec.asset}: {exc}") from exc

        actual_sha = digest.hexdigest().lower()
        if actual_sha != spec.sha256:
            raise EngineError(
                f"SHA-256 verification failed for {spec.asset}: "
                f"expected {spec.sha256}, got {actual_sha}."
            )

        if progress_cb:
            progress_cb(f"Verified SHA-256 for {spec.asset}; extracting...")
        extracted_exe = _safe_extract_zip(zip_path, extract_dir, spec.executable)

        stage_dir = resolved.engines_dir / f".{engine}.staging"
        if stage_dir.exists():
            shutil.rmtree(stage_dir)
        stage_dir.mkdir(parents=True, exist_ok=True)

        final_exe_in_stage = stage_dir / spec.executable
        shutil.copy2(extracted_exe, final_exe_in_stage)

        if os.name != "nt":
            os.chmod(final_exe_in_stage, 0o700)
        if sys.platform == "darwin" and shutil.which("xattr"):
            subprocess.run(
                ["xattr", "-dr", "com.apple.quarantine", str(final_exe_in_stage)],
                capture_output=True,
                check=False,
                shell=False,
            )

        meta = {
            "engine": engine,
            "version": spec.version,
            "asset": spec.asset,
            "archive_sha256": actual_sha,
            "binary_sha256": compute_sha256(final_exe_in_stage),
            "installed_at": datetime.now(UTC).isoformat(),
        }
        (stage_dir / ".installed.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

        if target_dir.exists():
            shutil.rmtree(target_dir)
        stage_dir.rename(target_dir)

    final_exe = target_dir / spec.executable
    if progress_cb:
        progress_cb(f"Installed {engine} engine {spec.version} successfully.")
    return final_exe


def ensure_all_engines(
    paths: AppPaths | None = None,
    force: bool = False,
    progress_cb: Callable[[str], None] | None = None,
) -> dict[str, Path]:
    resolved = paths or AppPaths.resolve()
    return {
        "image": install_engine("image", resolved, force=force, progress_cb=progress_cb),
        "video": install_engine("video", resolved, force=force, progress_cb=progress_cb),
    }


def _validate_float(value: Any, name: str, lo: float, hi: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number.") from exc
    if num < lo or num > hi:
        raise ValueError(f"{name} must be between {lo} and {hi}.")
    return num


def build_image_command(
    binary: Path,
    input_path: Path,
    output_path: Path,
    options: dict[str, Any] | None = None,
) -> list[str]:
    opts = options or {}
    cmd = [
        str(binary),
        "-i",
        str(input_path),
        "-o",
        str(output_path),
        "--no-banner",
    ]
    denoise = str(opts.get("denoise", "off")).lower()
    if denoise not in _DENOISE_MODES:
        raise ValueError(f"Unsupported denoise mode '{denoise}'.")
    if denoise != "off":
        cmd.extend(["--denoise", denoise])

    if opts.get("sigma") is not None and opts.get("sigma") != "":
        sigma = _validate_float(opts["sigma"], "sigma", 1.0, 150.0)
        cmd.extend(["--sigma", f"{sigma:g}"])

    if opts.get("strength") is not None and opts.get("strength") != "":
        strength = _validate_float(opts["strength"], "strength", 0.0, 300.0)
        cmd.extend(["--strength", f"{strength:g}"])

    if opts.get("threshold") is not None and opts.get("threshold") != "":
        threshold = _validate_float(opts["threshold"], "threshold", 0.0, 1.0)
        cmd.extend(["--threshold", f"{threshold:g}"])

    if bool(opts.get("force")):
        cmd.append("--force")

    if bool(opts.get("legacy")):
        cmd.append("--legacy")

    if bool(opts.get("no_legacy")):
        cmd.append("--no-legacy")

    if bool(opts.get("force_small")):
        cmd.append("--force-small")

    if bool(opts.get("force_large")):
        cmd.append("--force-large")

    region = str(opts.get("region") or "").strip()
    if region:
        if not _REGION_RE.match(region):
            raise ValueError(
                "region must match 'x,y,w,h', 'br:auto', 'br:mx,my,w,h', or 'br:auto,w,h'."
            )
        cmd.extend(["--region", region])

    fallback_region = str(opts.get("fallback_region") or "").strip()
    if fallback_region:
        if not _REGION_RE.match(fallback_region):
            raise ValueError(
                "fallback_region must match 'x,y,w,h', 'br:auto', 'br:mx,my,w,h', or 'br:auto,w,h'."
            )
        cmd.extend(["--fallback-region", fallback_region])

    if bool(opts.get("snap")):
        cmd.append("--snap")
        if opts.get("snap_threshold") is not None and opts.get("snap_threshold") != "":
            snap_t = _validate_float(opts["snap_threshold"], "snap_threshold", 0.0, 1.0)
            cmd.extend(["--snap-threshold", f"{snap_t:g}"])

    if opts.get("radius") is not None and opts.get("radius") != "":
        radius = int(_validate_float(opts["radius"], "radius", 1.0, 25.0))
        cmd.extend(["--radius", str(radius)])

    if bool(opts.get("verbose")):
        cmd.append("-v")

    return cmd


def build_video_command(
    binary: Path,
    input_path: Path,
    output_path: Path,
    options: dict[str, Any] | None = None,
) -> list[str]:
    opts = options or {}
    cmd = [
        str(binary),
        "-i",
        str(input_path),
        "-o",
        str(output_path),
        "--no-banner",
    ]

    if bool(opts.get("force")):
        cmd.append("--force")

    if bool(opts.get("legacy")):
        cmd.append("--legacy")

    if bool(opts.get("no_legacy")):
        cmd.append("--no-legacy")

    if bool(opts.get("ml")):
        cmd.append("--ml")

    if bool(opts.get("cpu")):
        cmd.append("--cpu")

    mark = str(opts.get("mark", "auto")).lower()
    if mark not in _VIDEO_MARKS:
        raise ValueError(f"Unsupported video mark '{mark}'.")
    if mark != "auto":
        cmd.extend(["--mark", mark])

    if opts.get("threshold") is not None and opts.get("threshold") != "":
        threshold = _validate_float(opts["threshold"], "threshold", 0.0, 1.0)
        cmd.extend(["--threshold", f"{threshold:g}"])

    if opts.get("denoise") is not None and opts.get("denoise") != "":
        denoise = str(opts["denoise"]).lower()
        if denoise not in _DENOISE_MODES:
            raise ValueError(f"Unsupported denoise mode '{denoise}'.")
        cmd.extend(["--denoise", denoise])

    if opts.get("sigma") is not None and opts.get("sigma") != "":
        sigma = _validate_float(opts["sigma"], "sigma", 1.0, 150.0)
        cmd.extend(["--sigma", f"{sigma:g}"])

    if opts.get("strength") is not None and opts.get("strength") != "":
        strength = _validate_float(opts["strength"], "strength", 0.0, 300.0)
        cmd.extend(["--strength", f"{strength:g}"])

    variant = str(opts.get("variant", "auto"))
    if variant not in _VIDEO_VARIANTS:
        raise ValueError(f"Unsupported video variant '{variant}'.")
    if variant != "auto":
        cmd.extend(["--variant", variant])

    region = str(opts.get("region") or "").strip()
    if region:
        if not _REGION_RE.match(region):
            raise ValueError(
                "region must match 'x,y,w,h', 'br:auto', 'br:mx,my,w,h', or 'br:auto,w,h'."
            )
        cmd.extend(["--region", region])

    fallback_region = str(opts.get("fallback_region") or "").strip()
    if fallback_region:
        if not _REGION_RE.match(fallback_region):
            raise ValueError(
                "fallback_region must match 'x,y,w,h', 'br:auto', 'br:mx,my,w,h', or 'br:auto,w,h'."
            )
        cmd.extend(["--fallback-region", fallback_region])

    if bool(opts.get("snap")):
        cmd.append("--snap")
        if opts.get("snap_threshold") is not None and opts.get("snap_threshold") != "":
            snap_t = _validate_float(opts["snap_threshold"], "snap_threshold", 0.0, 1.0)
            cmd.extend(["--snap-threshold", f"{snap_t:g}"])

    if opts.get("veo_alpha") is not None and opts.get("veo_alpha") != "":
        alpha = _validate_float(opts["veo_alpha"], "veo_alpha", 0.05, 3.0)
        cmd.extend(["--veo-alpha", f"{alpha:g}"])

    if opts.get("radius") is not None and opts.get("radius") != "":
        radius = int(_validate_float(opts["radius"], "radius", 1.0, 25.0))
        cmd.extend(["--radius", str(radius)])

    return cmd


def _copy_jpeg_app_segments(src_path: Path, dst_path: Path) -> bool:
    """Losslessly copy EXIF/XMP APP1 segments from JPEG input to JPEG output."""
    src_bytes = src_path.read_bytes()
    dst_bytes = dst_path.read_bytes()
    if not (src_bytes.startswith(b"\xff\xd8") and dst_bytes.startswith(b"\xff\xd8")):
        return False

    def _extract_app1(data: bytes) -> list[bytes]:
        pos = 2
        segments: list[bytes] = []
        while pos + 4 <= len(data):
            if data[pos] != 0xFF:
                break
            marker = data[pos + 1]
            if marker == 0xDA or marker == 0xD9:
                break
            if marker == 0x00 or (0xD0 <= marker <= 0xD7):
                pos += 2
                continue
            seg_len = struct.unpack(">H", data[pos + 2 : pos + 4])[0]
            end = pos + 2 + seg_len
            if end > len(data):
                break
            if marker == 0xE1:
                payload = data[pos + 4 : end]
                if payload.startswith((b"Exif\x00\x00", b"http://ns.adobe.com/xap/1.0/\x00")):
                    segments.append(data[pos:end])
            pos = end
        return segments

    src_app1 = _extract_app1(src_bytes)
    if not src_app1:
        return False
    dst_app1 = _extract_app1(dst_bytes)
    existing_prefixes = {seg[4:16] for seg in dst_app1}
    to_insert = [seg for seg in src_app1 if seg[4:16] not in existing_prefixes]
    if not to_insert:
        return False

    patched = dst_bytes[:2] + b"".join(to_insert) + dst_bytes[2:]
    dst_path.write_bytes(patched)
    return True


def _preserve_metadata(input_path: Path, output_path: Path, media_type: str) -> bool:
    """Keep source EXIF and XMP metadata on outputs where the format allows."""
    exiftool_bin = shutil.which("exiftool")
    if exiftool_bin:
        proc = subprocess.run(
            [
                exiftool_bin,
                "-overwrite_original",
                "-TagsFromFile",
                str(input_path),
                "-exif:all",
                "-xmp:all",
                "--Orientation",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            shell=False,
            check=False,
        )
        if proc.returncode == 0:
            return True

    if media_type == "image" and output_path.suffix.lower() in {".jpg", ".jpeg"}:
        return _copy_jpeg_app_segments(input_path, output_path)
    return False


_SAFE_META_TAGS_IMAGE = {
    "title": ("XMP:Title", "EXIF:ImageDescription"),
    "author": ("EXIF:Artist", "XMP:Creator"),
    "copyright": ("EXIF:Copyright", "XMP:Rights"),
    "comment": ("EXIF:UserComment", "XMP:Description"),
}

_SAFE_META_TAGS_VIDEO = {
    "title": ("ItemList:Title", "XMP:Title"),
    "author": ("ItemList:Author", "XMP:Creator"),
    "copyright": ("ItemList:Copyright", "XMP:Rights"),
    "comment": ("ItemList:Comment", "XMP:Description"),
}

_SKIP_META_KEYS = {
    "SourceFile",
    "ExifTool:ExifToolVersion",
    "File:FileName",
    "File:Directory",
    "File:FileSize",
    "File:FileModifyDate",
    "File:FileAccessDate",
    "File:FileInodeChangeDate",
    "File:FilePermissions",
    "System:FileName",
    "System:Directory",
}


def _clean_meta_value(raw: Any) -> str:
    txt = str(raw or "").replace("\r", " ").replace("\n", " ").replace("\x00", "").strip()
    return txt[:400]


def read_media_metadata(path: Path) -> dict[str, Any]:
    """Read embedded EXIF/XMP/container metadata safely for UI inspection."""
    if not path.is_file():
        return {}
    exiftool_bin = shutil.which("exiftool")
    if not exiftool_bin:
        return {}
    proc = subprocess.run(
        [exiftool_bin, "-json", "-G0", "-struct", str(path)],
        capture_output=True,
        text=True,
        timeout=15,
        shell=False,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {}
    try:
        parsed = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {}
    if not isinstance(parsed, list) or not parsed or not isinstance(parsed[0], dict):
        return {}
    clean: dict[str, Any] = {}
    for k, v in parsed[0].items():
        if k in _SKIP_META_KEYS or str(k).startswith("System:File"):
            continue
        clean[str(k)] = v
    return clean


def apply_custom_metadata(
    output_path: Path,
    media_type: str,
    custom_metadata: dict[str, Any] | None,
) -> bool:
    """Write user-authored Title/Author/Copyright/Comment fields to output_path via ExifTool."""
    if not custom_metadata or not output_path.is_file():
        return False
    tag_map = _SAFE_META_TAGS_IMAGE if media_type == "image" else _SAFE_META_TAGS_VIDEO
    arg_lines: list[str] = []
    for field, targets in tag_map.items():
        val = _clean_meta_value(custom_metadata.get(field))
        if val:
            for tag in targets:
                arg_lines.append(f"-{tag}={val}")
    if not arg_lines:
        return False

    exiftool_bin = shutil.which("exiftool")
    if not exiftool_bin:
        raise EngineError("ExifTool is required on PATH to edit or enter custom metadata fields.")

    stdin_payload = "\n".join(arg_lines) + f"\n{output_path}\n"
    proc = subprocess.run(
        [exiftool_bin, "-overwrite_original", "-q", "-@", "-"],
        input=stdin_payload,
        capture_output=True,
        text=True,
        timeout=30,
        shell=False,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "ExifTool write error").strip()
        raise EngineError(f"Failed to update metadata: {err}")
    return True


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text).strip()


def _has_matched_frames(lines: list[str]) -> bool:
    """Return True if summary reported >0 matched frames (or if line format has no frame ratio)."""
    for ln in reversed(lines):
        m = _MATCHED_FRAMES_RE.search(ln)
        if m:
            return int(m.group(1)) > 0
    return True


def _read_stream_chunks(pipe: Any, on_chunk: Callable[[str], None]) -> None:
    buf = bytearray()
    read_fn = getattr(pipe, "read1", None) or pipe.read
    while True:
        chunk = read_fn(4096)
        if not chunk:
            break
        normalized = chunk.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        buf.extend(normalized)
        while b"\n" in buf:
            idx = buf.index(b"\n")
            raw_line = bytes(buf[:idx])
            del buf[: idx + 1]
            line = _strip_ansi(raw_line.decode("utf-8", errors="replace"))
            if line:
                on_chunk(line)
    if buf:
        line = _strip_ansi(buf.decode("utf-8", errors="replace"))
        if line:
            on_chunk(line)


def _extract_engine_evidence(lines: list[str]) -> dict[str, Any]:
    """Parse confidence, region, variant, and correlation scores from engine logs."""
    evidence: dict[str, Any] = {"raw_lines": len(lines)}
    for ln in lines:
        m_scores = _DETECT_SCORES_RE.search(ln)
        if m_scores:
            evidence["spatial_score"] = float(m_scores.group(1))
            evidence["gradient_score"] = float(m_scores.group(2))
            evidence["variance_score"] = float(m_scores.group(3))
            evidence["confidence"] = float(m_scores.group(4))
        m_rem = _REMOVING_RE.search(ln)
        if m_rem:
            evidence["region"] = [
                int(m_rem.group(1)),
                int(m_rem.group(2)),
                int(m_rem.group(3).split("x")[0]),
                int(m_rem.group(3).split("x")[1]),
            ]
            evidence["size_label"] = m_rem.group(4).strip()
            evidence["profile_variant"] = m_rem.group(5).strip()
        m_pct = _CONF_PCT_RE.search(ln)
        if m_pct and "confidence" not in evidence:
            evidence["confidence"] = int(m_pct.group(1)) / 100.0
    return evidence


def _invoke_binary_once(
    cmd: list[str],
    cwd: Path,
    timeout_s: int,
    on_log: LogCallback | None = None,
    cancel_event: threading.Event | None = None,
    on_process: Callable[[subprocess.Popen[bytes] | None], None] | None = None,
) -> tuple[int, list[str]]:
    if cancel_event and cancel_event.is_set():
        return (-2, ["Job cancelled before execution."])

    lines: list[str] = []
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        shell=False,
        cwd=str(cwd),
    )
    if on_process:
        on_process(proc)

    def _handle_line(line: str) -> None:
        lines.append(line)
        if not on_log:
            return
        match = _PROGRESS_RE.search(line)
        if match:
            pct = max(15, min(95, int(match.group(1))))
            on_log("info", line, pct)
        elif "[SKIP]" in line:
            on_log("warning", line, None)
        elif "error" in line.lower() or "fail" in line.lower():
            on_log("error", line, None)
        else:
            on_log("info", line, None)

    try:
        if proc.stdout is not None:
            _read_stream_chunks(proc.stdout, _handle_line)
        exit_code = proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        return (-1, [f"Engine timed out after {timeout_s} seconds."])
    finally:
        if on_process:
            on_process(None)

    if cancel_event and cancel_event.is_set():
        return (-2, ["Job cancelled by user."])

    return (exit_code, lines)


def _make_diamond_template(size: int) -> tuple[list[float], float]:
    half = (size - 1) / 2.0
    tpl: list[float] = []
    for yy in range(size):
        ny = abs((yy - half) / half)
        for xx in range(size):
            nx = abs((xx - half) / half)
            tpl.append(1.0 if (nx**0.52) + (ny**0.52) <= 1.0 else 0.0)
    mean = sum(tpl) / len(tpl)
    centered = [v - mean for v in tpl]
    return centered, math.sqrt(sum(v * v for v in centered))


def detect_video_diamond_region(input_path: Path) -> str | None:
    """Locate a stationary bottom-right Gemini diamond across multiple video frames."""
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin or not input_path.is_file():
        return None
    try:
        from PIL import Image, ImageFilter

        probe = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "quiet",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height:format=duration",
                "-of",
                "csv=p=0",
                str(input_path),
            ],
            capture_output=True,
            text=True,
            timeout=10,
            shell=False,
            check=False,
        )
        if probe.returncode != 0 or not probe.stdout.strip():
            return None
        parts = [p for line in probe.stdout.strip().splitlines() for p in line.split(",") if p]
        if len(parts) < 2:
            return None
        w, h = int(parts[0]), int(parts[1])
        dur = float(parts[2]) if len(parts) > 2 else 5.0
        if w < 160 or h < 160:
            return None

        cw = min(w, max(240, int(w * 0.25)))
        ch = min(h, max(200, int(h * 0.32)))
        ox, oy = w - cw, h - ch
        sample_fps = max(0.5, min(2.0, 10.0 / max(1.0, dur)))

        extract = subprocess.run(
            [
                ffmpeg_bin,
                "-v",
                "quiet",
                "-i",
                str(input_path),
                "-vf",
                f"fps={sample_fps:.2f},crop={cw}:{ch}:{ox}:{oy}",
                "-vframes",
                "10",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "gray",
                "pipe:1",
            ],
            capture_output=True,
            timeout=20,
            shell=False,
            check=False,
        )
        raw = extract.stdout
        n = len(raw) // (cw * ch)
        if extract.returncode != 0 or n < 3:
            return None

        rad = max(14, min(w, h) // 36)
        diffs: list[list[float]] = []
        for i in range(n):
            im = Image.frombytes("L", (cw, ch), raw[i * cw * ch : (i + 1) * cw * ch])
            bl = im.filter(ImageFilter.GaussianBlur(radius=rad))
            p_im = list(getattr(im, "get_flattened_data", im.getdata)())
            p_bl = list(getattr(bl, "get_flattened_data", bl.getdata)())
            diffs.append([max(0.0, p_im[j] - p_bl[j]) for j in range(cw * ch)])

        idx_q = max(1, int(n * 0.25))
        stat_map = [sorted(diffs[f][j] for f in range(n))[idx_q] for j in range(cw * ch)]

        best_v, px, py = -1.0, 0, 0
        for yy in range(16, ch - 16):
            row = yy * cw
            for xx in range(16, cw - 16):
                v = stat_map[row + xx]
                if v > best_v:
                    best_v, px, py = v, xx, yy
        if best_v < 5.0:
            return None

        wsum, sx, sy = 0.0, 0.0, 0.0
        for yy in range(max(16, py - 32), min(ch - 16, py + 33)):
            for xx in range(max(16, px - 32), min(cw - 16, px + 33)):
                v = stat_map[yy * cw + xx]
                if v >= best_v * 0.25:
                    wsum += v
                    sx += xx * v
                    sy += yy * v
        if wsum <= 0:
            return None
        cx = ox + round(sx / wsum)
        cy = oy + round(sy / wsum)

        best_ncc = (-1.0, 0)
        for s in (36, 40, 44, 48, 52, 56, 64, 72, 96):
            if s > cw - 32 or s > ch - 32:
                continue
            tpl, tnorm = _make_diamond_template(s)
            for dy0 in (-2, 0, 2):
                for dx0 in (-2, 0, 2):
                    lx = cx - ox - s // 2 + dx0
                    ly = cy - oy - s // 2 + dy0
                    if lx < 0 or ly < 0 or lx + s > cw or ly + s > ch:
                        continue
                    patch: list[float] = []
                    for dy in range(s):
                        off = (ly + dy) * cw + lx
                        patch.extend(stat_map[off : off + s])
                    pm = sum(patch) / len(patch)
                    num = sum((pv - pm) * tv for pv, tv in zip(patch, tpl, strict=True))
                    pv2 = sum((pv - pm) ** 2 for pv in patch)
                    if pv2 > 1e-6:
                        ncc = num / (math.sqrt(pv2) * tnorm)
                        if ncc > best_ncc[0]:
                            best_ncc = (ncc, s)

        if best_ncc[0] < 0.58 or best_ncc[1] <= 0:
            return None

        box_size = max(32, min(96, round(best_ncc[1] * 0.75 / 2) * 2))
        rx = max(0, min(w - box_size, cx - box_size // 2))
        ry = max(0, min(h - box_size, cy - box_size // 2))
        return f"{rx},{ry},{box_size},{box_size}"
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _is_auto_video_mode(options: dict[str, Any] | None) -> bool:
    opts = options or {}
    if not opts.get("auto_fallback", True):
        return False
    return (
        not bool(opts.get("legacy"))
        and not bool(opts.get("force"))
        and not bool(opts.get("snap"))
        and str(opts.get("mark", "auto")).lower() == "auto"
        and str(opts.get("variant", "auto")) == "auto"
        and not str(opts.get("region") or "").strip()
    )


def run_engine(
    media_type: str,
    input_path: Path,
    output_path: Path,
    options: dict[str, Any] | None = None,
    paths: AppPaths | None = None,
    on_log: LogCallback | None = None,
    cancel_event: threading.Event | None = None,
    on_process: Callable[[subprocess.Popen[bytes] | None], None] | None = None,
) -> EngineResult:
    resolved = paths or AppPaths.resolve()
    opts = dict(options or {})
    if cancel_event and cancel_event.is_set():
        return EngineResult(status="cancelled", exit_code=-2, message="Job cancelled by user.")

    # Optional independent modular image restoration path
    # (reverse_alpha / inpaint_telea / inpaint_ns)
    restoration_method = str(opts.get("restoration_method") or "auto").lower()
    if media_type == "image" and restoration_method in {
        "reverse_alpha",
        "inpaint_telea",
        "inpaint_ns",
    }:
        from clearframe.watermark.pipeline import restore_image_modular

        status_str, det, rest = restore_image_modular(
            input_path,
            output_path,
            method=restoration_method,
            threshold=float(opts.get("threshold") or 0.25),
            region=str(opts.get("region") or ""),
            force=bool(opts.get("force")),
            radius=int(opts.get("radius") or 8),
            on_log=on_log,
        )
        ev_dict: dict[str, Any] = {"detection": det.to_dict()}
        if rest is not None:
            ev_dict["restoration"] = rest.to_dict()
        if status_str == "completed" and output_path.is_file():
            preserved = _finalize_output_metadata(input_path, output_path, media_type, opts, on_log)
            return EngineResult(
                status="completed",
                exit_code=0,
                message=f"Visible mark restored using modular {restoration_method}.",
                metadata_preserved=preserved,
                evidence=ev_dict,
            )
        return EngineResult(
            status="skipped",
            exit_code=1,
            message=det.inconclusive_reason or "Watermark detection confidence below threshold.",
            evidence=ev_dict,
        )

    engine_name = "image" if media_type == "image" else "video"
    binary = get_installed_executable(engine_name, resolved)
    if binary is None:
        if on_log:
            on_log("info", f"{engine_name} engine missing locally; installing...", 5)
        binary = install_engine(
            engine_name,
            resolved,
            progress_cb=(lambda msg: on_log("info", msg, 10)) if on_log else None,
        )

    if media_type == "image":
        opts.setdefault("verbose", True)

    stage_main = output_path.with_name(f"stage_{output_path.name}")
    stage_main.unlink(missing_ok=True)
    cmd = (
        build_image_command(binary, input_path, stage_main, opts)
        if media_type == "image"
        else build_video_command(binary, input_path, stage_main, opts)
    )
    timeout_s = SUBPROCESS_TIMEOUT_IMAGE if media_type == "image" else SUBPROCESS_TIMEOUT_VIDEO

    if on_log:
        on_log("info", f"Starting {engine_name} engine ({binary.name}).", 15)

    exit_code, lines = _invoke_binary_once(
        cmd,
        output_path.parent,
        timeout_s,
        on_log=on_log,
        cancel_event=cancel_event,
        on_process=on_process,
    )
    if exit_code == -2:
        stage_main.unlink(missing_ok=True)
        return EngineResult(status="cancelled", exit_code=-2, message="Job cancelled by user.")
    if exit_code == -1:
        stage_main.unlink(missing_ok=True)
        return EngineResult(status="failed", exit_code=-1, message=lines[-1])

    if exit_code == 0 and stage_main.is_file() and stage_main.stat().st_size > 0:
        stage_main.replace(output_path)
    else:
        stage_main.unlink(missing_ok=True)

    if exit_code == 1 and media_type == "video" and _is_auto_video_mode(opts):
        base_opts = dict(opts)
        fallback_passes: list[tuple[str, dict[str, Any], bool]] = []
        temporal_region = detect_video_diamond_region(input_path)
        if temporal_region:
            fallback_passes.append(
                (
                    f"Detected corner diamond at --region {temporal_region}; removing...",
                    {**base_opts, "region": temporal_region, "force": True, "threshold": 0.0},
                    True,
                )
            )
        fallback_passes.extend(
            [
                (
                    "Trying small Veo text profile (--mark veo)...",
                    {**base_opts, "mark": "veo", "threshold": base_opts.get("threshold") or 0.2},
                    False,
                ),
                (
                    "Trying multi-scale bottom-right search (--region br:auto --snap)...",
                    {
                        **base_opts,
                        "region": "br:auto",
                        "snap": True,
                        "snap_threshold": 0.5,
                        "threshold": 0.15,
                    },
                    True,
                ),
                (
                    "Trying 720p standard profile (--variant 720p-1)...",
                    {**base_opts, "variant": "720p-1", "threshold": 0.15},
                    True,
                ),
                (
                    "Trying 720p compact profile (--variant 720p-2)...",
                    {**base_opts, "variant": "720p-2", "threshold": 0.15},
                    True,
                ),
            ]
        )
        for label, pass_opts, require_matched in fallback_passes:
            if cancel_event and cancel_event.is_set():
                return EngineResult(
                    status="cancelled", exit_code=-2, message="Job cancelled by user."
                )
            if on_log:
                on_log("info", label, None)
            stage_out = output_path.with_name(f"fallback_{output_path.name}")
            stage_out.unlink(missing_ok=True)
            pass_cmd = build_video_command(binary, input_path, stage_out, pass_opts)
            p_code, p_lines = _invoke_binary_once(
                pass_cmd,
                output_path.parent,
                timeout_s,
                on_log=on_log,
                cancel_event=cancel_event,
                on_process=on_process,
            )
            if p_code == -2:
                stage_out.unlink(missing_ok=True)
                return EngineResult(
                    status="cancelled", exit_code=-2, message="Job cancelled by user."
                )
            if (
                p_code == 0
                and stage_out.is_file()
                and stage_out.stat().st_size > 0
                and (not require_matched or _has_matched_frames(p_lines))
            ):
                stage_out.replace(output_path)
                exit_code = 0
                lines = p_lines
                break
            stage_out.unlink(missing_ok=True)

    evidence = _extract_engine_evidence(lines)
    if exit_code == 0 and output_path.is_file() and output_path.stat().st_size > 0:
        preserved = _finalize_output_metadata(input_path, output_path, media_type, opts, on_log)
        return EngineResult(
            status="completed",
            exit_code=0,
            message="Visible watermark removed successfully.",
            metadata_preserved=preserved,
            evidence=evidence,
        )

    if exit_code == 1:
        skip_line = next((ln for ln in lines if "[SKIP]" in ln), "No visible watermark detected.")
        if media_type == "video" and _is_auto_video_mode(opts):
            skip_line = (
                f"{skip_line} Try selecting 'Veo text (legacy)' or 'Custom corner (Snap)' "
                "in Watermark type if the video has an older Veo or non-standard mark."
            )
        return EngineResult(
            status="skipped",
            exit_code=1,
            message=skip_line,
            evidence=evidence,
        )

    tail = lines[-1] if lines else f"Engine exited with code {exit_code}."
    return EngineResult(status="failed", exit_code=exit_code, message=tail, evidence=evidence)


def _finalize_output_metadata(
    input_path: Path,
    output_path: Path,
    media_type: str,
    opts: dict[str, Any],
    on_log: LogCallback | None,
) -> bool:
    preserved = _preserve_metadata(input_path, output_path, media_type)
    if on_log and preserved:
        on_log("info", "Preserved source EXIF/XMP metadata on output.", 97)
    custom_meta = opts.get("metadata")
    if (
        isinstance(custom_meta, dict)
        and any(str(v or "").strip() for v in custom_meta.values())
        and apply_custom_metadata(output_path, media_type, custom_meta)
    ):
        preserved = True
        if on_log:
            on_log("info", "Applied custom user metadata fields to output.", 99)
    privacy = opts.get("privacy")
    if isinstance(privacy, dict) and any(bool(v) for v in privacy.values()):
        from clearframe.metadata import strip_selective_metadata

        res = strip_selective_metadata(output_path, media_type, privacy)
        if res.get("changed") and on_log:
            cats = ", ".join(res.get("removed_categories") or [])
            on_log("info", f"Applied privacy metadata cleanup ({cats}).", 99)
    return preserved
