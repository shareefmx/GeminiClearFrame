from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageOps

from clearframe.watermark.detector import (
    DetectionResult,
    detect_image_watermark,
    detect_video_watermark,
)
from clearframe.watermark.restorer import (
    RestorationOutput,
    apply_inpainting,
    apply_reverse_alpha_blend,
    save_restored_image_atomic,
    validate_restoration,
)

LogCallback = Callable[[str, str, int | None], None]


def inspect_media_watermark(
    path: Path,
    media_type: str,
    threshold: float = 0.25,
    region: str = "",
) -> DetectionResult:
    """Inspect an image or video for candidate visible corner watermarks."""
    if media_type == "video":
        return detect_video_watermark(path, threshold=threshold)
    return detect_image_watermark(path, threshold=threshold, region_override=region)


def restore_image_modular(
    input_path: Path,
    output_path: Path,
    *,
    method: str = "reverse_alpha",
    threshold: float = 0.25,
    region: str = "",
    force: bool = False,
    radius: int = 8,
    on_log: LogCallback | None = None,
) -> tuple[str, DetectionResult, RestorationOutput | None]:
    """Run modular detect -> confidence gate -> restore -> validate pipeline on an image."""
    detection = detect_image_watermark(input_path, threshold=threshold, region_override=region)
    if on_log:
        on_log(
            "info",
            f"Modular detector: profile={detection.profile}, "
            f"confidence={detection.confidence:.2f}, threshold={threshold:.2f}.",
            25,
        )

    if not detection.detected and not force:
        if on_log:
            on_log(
                "warning",
                detection.inconclusive_reason or "Watermark confidence below threshold; skipped.",
                90,
            )
        return "skipped", detection, None

    if detection.region is None:
        return "skipped", detection, None

    with Image.open(input_path) as raw:
        before_img = ImageOps.exif_transpose(raw).copy()

    eff_alpha = 0.50
    if method == "inpaint_telea":
        after_img = apply_inpainting(before_img, detection.region, method="telea", radius=radius)
    elif method == "inpaint_ns":
        after_img = apply_inpainting(before_img, detection.region, method="ns", radius=radius)
    else:
        after_img, eff_alpha = apply_reverse_alpha_blend(before_img, detection.region)

    if on_log:
        on_log(
            "info",
            f"Applied modular '{method}' restoration at region {detection.region} "
            f"(alpha={eff_alpha:.2f}).",
            75,
        )

    residual_ratio, continuity, validated = validate_restoration(
        before_img, after_img, detection.region
    )
    notes = [
        f"Method: {method}",
        f"Residual edge energy ratio: {residual_ratio:.2f}",
        f"Boundary continuity score: {continuity:.2f}",
    ]
    if not validated:
        notes.append("Boundary discontinuity detected; consider trying Telea/NS or pinned engine.")

    save_restored_image_atomic(after_img, input_path, output_path)
    restoration = RestorationOutput(
        method=method,
        region=detection.region,
        estimated_alpha=eff_alpha,
        residual_ratio=residual_ratio,
        edge_continuity=continuity,
        validated=validated,
        notes=notes,
    )
    return "completed", detection, restoration
