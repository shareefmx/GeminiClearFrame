from pathlib import Path

from app.adapters.image_adapter import (
    WatermarkBox,
    WatermarkDetectionResult,
    WatermarkKind,
    build_gemini_star_template,
    build_veo_wordmark_template,
    detect_watermark_three_stage,
)
from app.adapters.video_adapter import probe_video_frames
from app.core.config import Settings
from app.services.video_reader import read_video_metadata

__all__ = [
    "WatermarkBox",
    "WatermarkDetectionResult",
    "WatermarkKind",
    "build_gemini_star_template",
    "build_veo_wordmark_template",
    "detect_visible_watermark",
    "detect_visible_watermark_image",
    "detect_visible_watermark_video",
]


def detect_visible_watermark_image(path: Path) -> WatermarkDetectionResult:
    import cv2

    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return WatermarkDetectionResult(detected=False, frames_sampled=0)
    return detect_watermark_three_stage(img, frame_index=None)


def detect_visible_watermark_video(
    path: Path,
    settings: Settings,
    max_frames: int = 12,
) -> WatermarkDetectionResult:
    vmeta = read_video_metadata(path, settings)
    out = probe_video_frames(
        path=path,
        job_id=f"probe_{path.stem}",
        container_info=vmeta.container_info,
        settings=settings,
        max_frames=max_frames,
        raw_streams=vmeta.raw_streams,
        raw_format=vmeta.raw_format,
    )
    return out.watermark


def detect_visible_watermark(
    path: Path,
    mime: str,
    settings: Settings,
) -> WatermarkDetectionResult:
    if mime.startswith("video/"):
        return detect_visible_watermark_video(path, settings)
    return detect_visible_watermark_image(path)
