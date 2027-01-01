"""Modular visible watermark detection, scoring, restoration, and validation."""

from clearframe.watermark.detector import (
    CANONICAL_PROFILES,
    DetectionResult,
    WatermarkProfile,
    detect_image_watermark,
    detect_video_watermark,
)
from clearframe.watermark.pipeline import (
    inspect_media_watermark,
    restore_image_modular,
)
from clearframe.watermark.restorer import (
    RestorationOutput,
    apply_inpainting,
    apply_reverse_alpha_blend,
    validate_restoration,
)

__all__ = [
    "CANONICAL_PROFILES",
    "DetectionResult",
    "RestorationOutput",
    "WatermarkProfile",
    "apply_inpainting",
    "apply_reverse_alpha_blend",
    "detect_image_watermark",
    "detect_video_watermark",
    "inspect_media_watermark",
    "restore_image_modular",
    "validate_restoration",
]
