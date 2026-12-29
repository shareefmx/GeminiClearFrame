"""Read-only Video Analysis Adapter for MediaLens.

Multi-frame probing (up to 12 frames across the video timeline) and bottom-right corner
search are inspired by allenk/VeoWatermarkRemover. Because VeoWatermarkRemover distributes
demo binaries rather than buildable source in its Git repository, MediaLens runs a
verified local FFmpeg + FFprobe + OpenCV read-only inspection pipeline.
"""

import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2

from app.adapters.image_adapter import (
    WatermarkDetectionResult,
    detect_watermark_three_stage,
)
from app.core.config import Settings
from app.models.schemas import ToolStatus


@dataclass(frozen=True)
class SampledFrameResult:
    index: int
    timestamp_sec: float
    filename: str
    detected: bool
    kind: str | None
    confidence: float
    spatial_score: float
    gradient_score: float
    variance_score: float
    box: dict[str, int] | None


@dataclass(frozen=True)
class VideoAnalysisOutput:
    watermark: WatermarkDetectionResult
    technical: dict[str, Any]
    frames: list[SampledFrameResult]


def check_video_adapter_status(settings: Settings) -> ToolStatus:
    ffmpeg_path = shutil.which(settings.ffmpeg_bin)
    ffprobe_path = shutil.which(settings.ffprobe_bin)
    external_veo = shutil.which(settings.veo_bin) if settings.veo_bin else None
    if not ffmpeg_path or not ffprobe_path:
        return ToolStatus(
            available=False,
            version=None,
            detail="ffmpeg/ffprobe required for video adapter",
        )
    detail = "12-frame FFmpeg + OpenCV read-only probe active"
    if external_veo:
        detail += f" (external CLI detected: {Path(external_veo).name})"
    return ToolStatus(available=True, version=f"cv2-{cv2.__version__}", detail=detail)


def _parse_fps(raw_rate: str | None) -> float | None:
    if not raw_rate or raw_rate == "0/0":
        return None
    if "/" in raw_rate:
        num, den = raw_rate.split("/", 1)
        try:
            n = float(num)
            d = float(den)
            return round(n / d, 3) if d > 0 else None
        except ValueError:
            return None
    try:
        return round(float(raw_rate), 3)
    except ValueError:
        return None


def extract_video_technical_properties(
    container_info: dict[str, Any],
    raw_streams: list[dict[str, Any]] | None = None,
    raw_format: dict[str, Any] | None = None,
) -> dict[str, Any]:
    streams = raw_streams or container_info.get("streams", [])
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    primary_v = video_streams[0] if video_streams else {}
    primary_a = audio_streams[0] if audio_streams else {}

    fmt_tags = (raw_format or {}).get("tags", {}) if isinstance(raw_format, dict) else {}
    duration_raw = (raw_format or {}).get("duration") or container_info.get("duration")
    bit_rate_raw = (raw_format or {}).get("bit_rate") or container_info.get("bit_rate")

    return {
        "kind": "video",
        "container_format": container_info.get("format_name"),
        "duration_sec": round(float(duration_raw), 3) if duration_raw else None,
        "bitrate": int(bit_rate_raw) if bit_rate_raw and str(bit_rate_raw).isdigit() else None,
        "width": primary_v.get("width"),
        "height": primary_v.get("height"),
        "video_codec": primary_v.get("codec_name"),
        "fps": _parse_fps(primary_v.get("avg_frame_rate") or primary_v.get("r_frame_rate")),
        "frame_count": (
            int(primary_v["nb_frames"])
            if primary_v.get("nb_frames") and str(primary_v["nb_frames"]).isdigit()
            else None
        ),
        "audio_codec": primary_a.get("codec_name") if primary_a else None,
        "video_streams": len(video_streams),
        "audio_streams": len(audio_streams),
        "creation_timestamp": fmt_tags.get("creation_time"),
    }


def probe_video_frames(
    path: Path,
    job_id: str,
    container_info: dict[str, Any],
    settings: Settings,
    max_frames: int = 12,
    raw_streams: list[dict[str, Any]] | None = None,
    raw_format: dict[str, Any] | None = None,
) -> VideoAnalysisOutput:
    t0 = time.perf_counter()
    tech = extract_video_technical_properties(container_info, raw_streams, raw_format)
    ffmpeg_path = shutil.which(settings.ffmpeg_bin)
    if not ffmpeg_path:
        return VideoAnalysisOutput(
            watermark=WatermarkDetectionResult(detected=False, frames_sampled=0),
            technical=tech,
            frames=[],
        )

    job_frames_dir = settings.frames_dir / job_id
    job_frames_dir.mkdir(parents=True, exist_ok=True)
    out_pattern = str(job_frames_dir / "frame_%02d.png")

    duration = tech.get("duration_sec") or 1.0
    # Sample evenly across the first 90% (up to max_frames) to avoid intro fade-ins
    fps_expr = f"{max_frames}/{max(duration, 1.0):.3f}"
    try:
        subprocess.run(  # noqa: S603
            [
                ffmpeg_path,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(path),
                "-vf",
                f"fps={fps_expr}",
                "-frames:v",
                str(max_frames),
                out_pattern,
            ],
            capture_output=True,
            text=True,
            timeout=settings.subprocess_timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return VideoAnalysisOutput(
            watermark=WatermarkDetectionResult(detected=False, frames_sampled=0),
            technical=tech,
            frames=[],
        )

    frame_files = sorted(job_frames_dir.glob("frame_*.png"))
    sampled: list[SampledFrameResult] = []
    best: WatermarkDetectionResult | None = None

    total = max(1, len(frame_files))
    for idx, frame_path in enumerate(frame_files):
        gray = cv2.imread(str(frame_path), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            continue
        res = detect_watermark_three_stage(gray, frame_index=idx)
        ts = round((idx / total) * float(duration), 2)
        box_dict = (
            {
                "x": res.box.x,
                "y": res.box.y,
                "width": res.box.width,
                "height": res.box.height,
                "image_width": res.box.image_width,
                "image_height": res.box.image_height,
            }
            if res.box
            else None
        )
        sampled.append(
            SampledFrameResult(
                index=idx,
                timestamp_sec=ts,
                filename=frame_path.name,
                detected=res.detected,
                kind=res.kind,
                confidence=res.confidence,
                spatial_score=res.spatial_score,
                gradient_score=res.gradient_score,
                variance_score=res.variance_score,
                box=box_dict,
            )
        )
        if res.detected and (best is None or res.confidence > best.confidence):
            best = res

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    if best is not None:
        final_wm = WatermarkDetectionResult(
            detected=True,
            kind=best.kind,
            confidence=best.confidence,
            spatial_score=best.spatial_score,
            gradient_score=best.gradient_score,
            variance_score=best.variance_score,
            variant=best.variant,
            region=best.region,
            method="veo_multiframe_ncc_read_only",
            duration_ms=elapsed_ms,
            box=best.box,
            frames_sampled=len(sampled),
            evidence=best.evidence,
        )
    else:
        final_wm = WatermarkDetectionResult(
            detected=False,
            method="veo_multiframe_ncc_read_only",
            duration_ms=elapsed_ms,
            frames_sampled=len(sampled),
        )

    return VideoAnalysisOutput(watermark=final_wm, technical=tech, frames=sampled)
