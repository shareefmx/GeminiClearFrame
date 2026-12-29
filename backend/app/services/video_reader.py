import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.errors import AppError
from app.models.schemas import EvidenceItem

_VIDEO_AI_KEYWORDS = (
    "veo",
    "sora",
    "runway",
    "kling",
    "pika",
    "luma",
    "google ai",
    "trainedalgorithmicmedia",
    "compositewithtrainedalgorithmicmedia",
    "ai generated",
    "ai-generated",
    "synthesia",
    "heygen",
)


@dataclass(frozen=True)
class VideoMetadataAnalysis:
    container_info: dict[str, Any]
    raw_streams: list[dict[str, Any]] = field(default_factory=list)
    raw_format: dict[str, Any] = field(default_factory=dict)
    evidence: list[EvidenceItem] = field(default_factory=list)


def read_video_metadata(path: Path, settings: Settings) -> VideoMetadataAnalysis:
    ffprobe_path = shutil.which(settings.ffprobe_bin)
    if not ffprobe_path:
        raise AppError(
            code="FFPROBE_MISSING",
            message="ffprobe binary is not available on this system.",
            hint="Install FFmpeg/ffprobe and verify GET /api/health.",
            status_code=500,
        )

    try:
        proc = subprocess.run(  # noqa: S603
            [
                ffprobe_path,
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=settings.subprocess_timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AppError(
            code="FFPROBE_TIMEOUT",
            message="ffprobe container inspection timed out.",
            hint="Try a smaller video file or verify container integrity.",
            status_code=504,
        ) from exc

    if proc.returncode != 0 or not proc.stdout.strip():
        raise AppError(
            code="FFPROBE_ERROR",
            message="ffprobe failed to inspect the video container.",
            hint="Verify the uploaded file is a valid MP4, MOV, MKV, WEBM, or AVI video.",
            status_code=422,
        )

    try:
        parsed = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise AppError(
            code="FFPROBE_ERROR",
            message="ffprobe returned invalid JSON output.",
            hint="Retry inspection or verify the video container.",
            status_code=422,
        ) from exc

    fmt = parsed.get("format", {}) if isinstance(parsed, dict) else {}
    streams = parsed.get("streams", []) if isinstance(parsed, dict) else []

    tags: dict[str, Any] = {}
    if isinstance(fmt.get("tags"), dict):
        for k, v in fmt["tags"].items():
            tags[f"format:{k}"] = v

    stream_summaries: list[dict[str, Any]] = []
    raw_streams: list[dict[str, Any]] = []
    for idx, st in enumerate(streams):
        if not isinstance(st, dict):
            continue
        raw_streams.append(st)
        stream_summaries.append(
            {
                "index": idx,
                "codec_type": st.get("codec_type"),
                "codec_name": st.get("codec_name"),
                "width": st.get("width"),
                "height": st.get("height"),
            }
        )
        if isinstance(st.get("tags"), dict):
            for k, v in st["tags"].items():
                tags[f"stream{idx}:{k}"] = v

    evidence: list[EvidenceItem] = []
    for field_name, raw_val in tags.items():
        val_str = str(raw_val)
        lowered_key = field_name.lower()
        lowered_val = val_str.lower()
        if "digitalsourcetype" in lowered_key or any(
            kw in lowered_val for kw in _VIDEO_AI_KEYWORDS
        ):
            evidence.append(
                EvidenceItem(
                    source="video",
                    field=field_name,
                    value=val_str[:500],
                    strength="unsigned",
                )
            )

    container_info = {
        "format_name": fmt.get("format_name"),
        "duration": fmt.get("duration"),
        "bit_rate": fmt.get("bit_rate"),
        "streams": stream_summaries,
        "tags": tags,
    }
    return VideoMetadataAnalysis(
        container_info=container_info,
        raw_streams=raw_streams,
        raw_format=fmt if isinstance(fmt, dict) else {},
        evidence=evidence,
    )
