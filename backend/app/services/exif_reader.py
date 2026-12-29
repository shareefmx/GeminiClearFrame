import json
import shutil
import struct
import subprocess
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.errors import AppError
from app.models.schemas import EvidenceItem

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_GENERATOR_KEYS = {
    "parameters",
    "prompt",
    "workflow",
    "sd-metadata",
    "invokeai_metadata",
    "dream",
    "generation_time",
}
_AI_SOFTWARE_KEYWORDS = (
    "stable diffusion",
    "comfyui",
    "automatic1111",
    "midjourney",
    "dall-e",
    "dall·e",
    "firefly",
    "imagen",
    "gemini",
    "novelai",
    "invokeai",
    "flux",
    "google ai",
    "generative fill",
    "sora",
    "veo",
    "runway",
)


@dataclass(frozen=True)
class MetadataAnalysis:
    tags: dict[str, Any]
    png_chunks: dict[str, str] = field(default_factory=dict)
    evidence: list[EvidenceItem] = field(default_factory=list)


def read_png_text_chunks(path: Path) -> dict[str, str]:
    data = path.read_bytes()
    if not data.startswith(_PNG_SIGNATURE):
        return {}

    chunks: dict[str, str] = {}
    offset = len(_PNG_SIGNATURE)
    length_total = len(data)

    while offset + 12 <= length_total:
        chunk_len = struct.unpack(">I", data[offset : offset + 4])[0]
        chunk_type = data[offset + 4 : offset + 8]
        data_start = offset + 8
        data_end = data_start + chunk_len
        if data_end + 4 > length_total:
            break

        payload = data[data_start:data_end]
        if chunk_type == b"tEXt" and b"\x00" in payload:
            key_b, val_b = payload.split(b"\x00", 1)
            key = key_b.decode("latin-1", errors="replace").strip()
            val = val_b.decode("utf-8", errors="replace")
            if key:
                chunks[key] = val
        elif chunk_type == b"zTXt" and b"\x00" in payload:
            key_b, rest = payload.split(b"\x00", 1)
            if len(rest) >= 2 and rest[0] == 0:
                try:
                    val = zlib.decompress(rest[1:]).decode("utf-8", errors="replace")
                    key = key_b.decode("latin-1", errors="replace").strip()
                    if key:
                        chunks[key] = val
                except zlib.error:
                    pass
        elif chunk_type == b"iTXt" and b"\x00" in payload:
            parts = payload.split(b"\x00", 5)
            if len(parts) >= 6:
                key_b, comp_flag_b, _comp_method_b, _lang, _trans, text_b = (
                    parts[0],
                    parts[1][:1],
                    parts[1][1:2],
                    parts[2],
                    parts[3],
                    parts[5],
                )
                if len(parts) == 6:
                    # iTXt format: keyword\0 comp_flag(1) comp_method(1) lang\0 trans\0 text
                    pass
                # Re-parse iTXt cleanly after first null
                null1 = payload.find(b"\x00")
                if null1 != -1 and null1 + 3 <= len(payload):
                    key = payload[:null1].decode("utf-8", errors="replace").strip()
                    comp_flag = payload[null1 + 1]
                    rest = payload[null1 + 3 :]
                    null2 = rest.find(b"\x00")
                    if null2 != -1:
                        rest2 = rest[null2 + 1 :]
                        null3 = rest2.find(b"\x00")
                        if null3 != -1:
                            raw_text = rest2[null3 + 1 :]
                            if comp_flag == 1:
                                try:
                                    raw_text = zlib.decompress(raw_text)
                                except zlib.error:
                                    raw_text = b""
                            if key and raw_text:
                                chunks[key] = raw_text.decode("utf-8", errors="replace")
                _ = (key_b, comp_flag_b, text_b)

        if chunk_type == b"IEND":
            break
        offset = data_end + 4

    return chunks


def run_exiftool(path: Path, settings: Settings) -> dict[str, Any]:
    exiftool_path = shutil.which(settings.exiftool_bin)
    if not exiftool_path:
        raise AppError(
            code="EXIFTOOL_MISSING",
            message="ExifTool binary is not available on this system.",
            hint="Install ExifTool and verify GET /api/health.",
            status_code=500,
        )

    try:
        proc = subprocess.run(  # noqa: S603
            [exiftool_path, "-j", "-G1", "-a", "-u", "-s", str(path)],
            capture_output=True,
            text=True,
            timeout=settings.subprocess_timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AppError(
            code="EXIFTOOL_TIMEOUT",
            message="ExifTool metadata extraction timed out.",
            hint="Try a smaller file or verify media integrity.",
            status_code=504,
        ) from exc

    if proc.returncode != 0 and not proc.stdout.strip():
        err = (proc.stderr or "ExifTool failed").strip()
        raise AppError(
            code="EXIFTOOL_ERROR",
            message=f"ExifTool failed to read metadata: {err}",
            hint="Ensure the file is a valid image or video.",
            status_code=422,
        )

    try:
        parsed = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        return {}

    if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
        return parsed[0]
    return {}


def _source_from_group_key(key: str) -> str:
    lowered = key.lower()
    if "iptc" in lowered:
        return "iptc"
    if "xmp" in lowered:
        return "xmp"
    if "png" in lowered:
        return "png"
    if "quicktime" in lowered or "track" in lowered:
        return "video"
    return "exif"


def read_image_metadata(path: Path, settings: Settings, mime: str) -> MetadataAnalysis:
    tags = run_exiftool(path, settings)
    png_chunks = read_png_text_chunks(path) if mime == "image/png" else {}
    evidence: list[EvidenceItem] = []
    seen: set[tuple[str, str, str]] = set()

    def add_evidence(source: str, field: str, value: str) -> None:
        trimmed = value.strip()
        if len(trimmed) > 500:
            trimmed = trimmed[:497] + "..."
        key = (source, field, trimmed)
        if key not in seen and trimmed:
            seen.add(key)
            evidence.append(
                EvidenceItem(
                    source=source,  # type: ignore[arg-type]
                    field=field,
                    value=trimmed,
                    strength="unsigned",
                )
            )

    # 1. Inspect ExifTool tags for IPTC/XMP DigitalSourceType and AI software tags
    for full_key, raw_val in tags.items():
        if raw_val is None:
            continue
        val_str = str(raw_val)
        lowered_key = full_key.lower()
        lowered_val = val_str.lower()

        if "digitalsourcetype" in lowered_key:
            if any(
                tok in lowered_val
                for tok in (
                    "trainedalgorithmicmedia",
                    "compositewithtrainedalgorithmicmedia",
                    "algorithmicmedia",
                    "algorithmicallyenhanced",
                    "compositesynthetic",
                    "digitalcreation",
                )
            ):
                src = "iptc" if "iptc" in lowered_key else "xmp"
                add_evidence(src, full_key, val_str)
            continue

        if any(
            marker in lowered_key
            for marker in (
                "software",
                "creatortool",
                "credit",
                "description",
                "usercomment",
                "comment",
                "parameters",
                "prompt",
                "workflow",
            )
        ) and any(kw in lowered_val for kw in _AI_SOFTWARE_KEYWORDS):
            add_evidence(_source_from_group_key(full_key), full_key, val_str)

    # 2. Inspect PNG text chunks for AI generator parameters (A1111, ComfyUI, NovelAI, etc.)
    for chunk_key, chunk_val in png_chunks.items():
        lowered_k = chunk_key.lower()
        lowered_v = chunk_val.lower()
        if lowered_k in _PNG_GENERATOR_KEYS:
            if (
                lowered_k == "parameters"
                and ("steps:" in lowered_v or "sampler:" in lowered_v or "cfg scale:" in lowered_v)
                or lowered_k in {"prompt", "workflow", "sd-metadata", "invokeai_metadata", "dream"}
            ):
                add_evidence("png", chunk_key, chunk_val)
        elif any(kw in lowered_v for kw in _AI_SOFTWARE_KEYWORDS):
            add_evidence("png", chunk_key, chunk_val)

    return MetadataAnalysis(tags=tags, png_chunks=png_chunks, evidence=evidence)
