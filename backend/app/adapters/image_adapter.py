"""Read-only Image Analysis Adapter for MediaLens.

Three-stage visible watermark detection (Spatial NCC, Gradient NCC, and Variance Analysis)
across V2 (Gemini 3.5+) and V1 (Legacy pre-3.5) corner profiles is inspired by
allenk/GeminiWatermarkTool (MIT License, Copyright (c) 2024 AllenK / Kwyshell).

MediaLens executes detection in strictly read-only mode and never modifies image pixels
or strips visible/invisible attribution watermarks.
"""

import math
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import cv2
import numpy as np
from PIL import Image

from app.core.config import Settings
from app.models.schemas import EvidenceItem, ToolStatus

WatermarkKind = Literal["gemini_watermark", "veo_watermark"]

_MODE_BIT_DEPTH = {
    "1": 1,
    "L": 8,
    "P": 8,
    "RGB": 24,
    "RGBA": 32,
    "CMYK": 32,
    "YCbCr": 24,
    "I": 32,
    "F": 32,
    "I;16": 16,
}


@dataclass(frozen=True)
class WatermarkBox:
    x: int
    y: int
    width: int
    height: int
    image_width: int
    image_height: int
    frame_index: int | None = None


@dataclass(frozen=True)
class WatermarkDetectionResult:
    detected: bool
    kind: WatermarkKind | None = None
    confidence: float = 0.0
    spatial_score: float = 0.0
    gradient_score: float = 0.0
    variance_score: float = 0.0
    variant: str | None = None
    region: str | None = None
    method: str = "three_stage_ncc_read_only"
    duration_ms: int = 0
    box: WatermarkBox | None = None
    frames_sampled: int = 0
    evidence: EvidenceItem | None = None


def check_image_adapter_status(settings: Settings) -> ToolStatus:
    external_bin = shutil.which(settings.gwt_bin) if settings.gwt_bin else None
    note = (
        f"3-stage NCC active (external CLI detected: {Path(external_bin).name})"
        if external_bin
        else "3-stage OpenCV NCC active (read-only)"
    )
    return ToolStatus(available=True, version=f"cv2-{cv2.__version__}", detail=note)


def build_gemini_star_template(size: int = 48) -> np.ndarray:
    """Build a canonical 4-pointed concave astroid star template (Gemini sparkle)."""
    canvas = np.zeros((size, size), dtype=np.float32)
    coords = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    yy, xx = np.meshgrid(coords, coords)
    dist = np.power(np.abs(xx), 0.46) + np.power(np.abs(yy), 0.46)
    canvas[dist <= 0.88] = 1.0
    blurred = cv2.GaussianBlur(canvas, (3, 3), 0.6).astype(np.float32)
    return (blurred * 255.0).astype(np.float32)


def build_veo_wordmark_template(width: int = 84, height: int = 34) -> np.ndarray:
    """Build a canonical 'Veo' visible badge/wordmark template."""
    canvas = np.zeros((height, width), dtype=np.uint8)
    cv2.putText(
        canvas,
        "Veo",
        (10, int(height * 0.74)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.92,
        255,
        2,
        cv2.LINE_AA,
    )
    return cv2.GaussianBlur(canvas.astype(np.float32), (3, 3), 0.45)


def _gradient_magnitude(img_f32: np.ndarray) -> np.ndarray:
    gx = cv2.Sobel(img_f32, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(img_f32, cv2.CV_32F, 0, 1, ksize=3)
    return cv2.magnitude(gx, gy)


def _star_concavity_ratio(patch: np.ndarray) -> float:
    h, w = patch.shape[:2]
    if h < 12 or w < 12:
        return 0.0
    cy, cx = h // 2, w // 2
    arm_y = max(2, h // 5)
    arm_x = max(2, w // 5)
    arms = [
        patch[max(0, cy - arm_y) : min(h, cy + arm_y), max(0, cx - 2) : min(w, cx + 2)],
        patch[max(0, cy - 2) : min(h, cy + 2), max(0, cx - arm_x) : min(w, cx + arm_x)],
    ]
    arm_mean = float(np.mean([np.mean(a) for a in arms if a.size > 0]))
    q_h = max(2, h // 4)
    q_w = max(2, w // 4)
    diagonals = [
        patch[0:q_h, 0:q_w],
        patch[0:q_h, w - q_w : w],
        patch[h - q_h : h, 0:q_w],
        patch[h - q_h : h, w - q_w : w],
    ]
    diag_mean = float(np.mean([np.mean(d) for d in diagonals if d.size > 0]))
    center_val = float(
        np.mean(patch[max(0, cy - 2) : min(h, cy + 2), max(0, cx - 2) : min(w, cx + 2)])
    )
    if center_val <= diag_mean + 6.0:
        return 0.0
    return (arm_mean - diag_mean) / max(1.0, center_val - diag_mean)


def detect_watermark_three_stage(
    gray: np.ndarray,
    frame_index: int | None = None,
) -> WatermarkDetectionResult:
    """Three-stage NCC detection on bottom-right ROI without mutating pixels."""
    t0 = time.perf_counter()
    img_h, img_w = gray.shape[:2]
    if img_h < 48 or img_w < 48:
        return WatermarkDetectionResult(detected=False, frames_sampled=1)

    roi_x = int(img_w * 0.68)
    roi_y = int(img_h * 0.68)
    roi = gray[roi_y:img_h, roi_x:img_w].astype(np.float32)
    roi_grad = _gradient_magnitude(roi)
    roi_h, roi_w = roi.shape[:2]

    best_kind: WatermarkKind | None = None
    best_conf = 0.0
    best_spatial = 0.0
    best_grad = 0.0
    best_var = 0.0
    best_variant: str | None = None
    best_box: WatermarkBox | None = None

    # 1. Veo wordmark check across scales
    base_veo = build_veo_wordmark_template()
    for scale in (0.65, 0.85, 1.0, 1.25, 1.5, 1.8):
        tw = int(round(base_veo.shape[1] * scale))
        th = int(round(base_veo.shape[0] * scale))
        if tw >= roi_w or th >= roi_h or tw < 24 or th < 12:
            continue
        tmpl = cv2.resize(base_veo, (tw, th), interpolation=cv2.INTER_AREA)
        tmpl_grad = _gradient_magnitude(tmpl)
        res_spatial = cv2.matchTemplate(roi, tmpl, cv2.TM_CCOEFF_NORMED)
        _, max_spatial, _, max_loc = cv2.minMaxLoc(res_spatial)
        if max_spatial < 0.78:
            continue

        patch = roi[max_loc[1] : max_loc[1] + th, max_loc[0] : max_loc[0] + tw]
        patch_grad = roi_grad[max_loc[1] : max_loc[1] + th, max_loc[0] : max_loc[0] + tw]
        grad_score = float(cv2.matchTemplate(patch_grad, tmpl_grad, cv2.TM_CCOEFF_NORMED)[0][0])
        var_score = min(1.0, float(np.std(patch)) / 40.0)
        combined = 0.65 * float(max_spatial) + 0.25 * max(0.0, grad_score) + 0.10 * var_score

        if float(np.std(patch)) > 12.0 and grad_score >= 0.45 and combined > best_conf:
            best_conf = combined
            best_spatial = float(max_spatial)
            best_grad = max(0.0, grad_score)
            best_var = var_score
            best_kind = "veo_watermark"
            best_variant = "Veo legacy wordmark"
            best_box = WatermarkBox(
                x=roi_x + int(max_loc[0]),
                y=roi_y + int(max_loc[1]),
                width=tw,
                height=th,
                image_width=img_w,
                image_height=img_h,
                frame_index=frame_index,
            )

    # 2. Gemini 4-pointed star across V2 (36px / scaled) and V1 (48px / 96px) sizes
    base_star = build_gemini_star_template(48)
    for target_size in (18, 24, 30, 36, 44, 48, 56, 72, 96):
        if target_size >= roi_w or target_size >= roi_h:
            continue
        tmpl = cv2.resize(base_star, (target_size, target_size), interpolation=cv2.INTER_AREA)
        tmpl_grad = _gradient_magnitude(tmpl)
        res_spatial = cv2.matchTemplate(roi, tmpl, cv2.TM_CCOEFF_NORMED)
        _, max_spatial, _, max_loc = cv2.minMaxLoc(res_spatial)
        if max_spatial < 0.76:
            continue

        patch = roi[max_loc[1] : max_loc[1] + target_size, max_loc[0] : max_loc[0] + target_size]
        patch_grad = roi_grad[
            max_loc[1] : max_loc[1] + target_size, max_loc[0] : max_loc[0] + target_size
        ]
        concavity = _star_concavity_ratio(patch)
        grad_score = float(cv2.matchTemplate(patch_grad, tmpl_grad, cv2.TM_CCOEFF_NORMED)[0][0])
        var_score = min(1.0, float(np.std(patch)) / 36.0)
        combined = 0.65 * float(max_spatial) + 0.25 * max(0.0, grad_score) + 0.10 * var_score

        if float(np.std(patch)) > 10.0 and concavity >= 0.25 and combined > best_conf:
            best_conf = combined
            best_spatial = float(max_spatial)
            best_grad = max(0.0, grad_score)
            best_var = var_score
            best_kind = "gemini_watermark"
            best_variant = (
                "V2 (Gemini 3.5+ 36px profile)"
                if target_size <= 40
                else "V1/Large (48px/96px profile)"
            )
            best_box = WatermarkBox(
                x=roi_x + int(max_loc[0]),
                y=roi_y + int(max_loc[1]),
                width=target_size,
                height=target_size,
                image_width=img_w,
                image_height=img_h,
                frame_index=frame_index,
            )

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    if best_kind is None or best_box is None:
        return WatermarkDetectionResult(
            detected=False,
            duration_ms=elapsed_ms,
            frames_sampled=1,
        )

    conf = round(min(1.0, max(0.0, best_conf)), 4)
    return WatermarkDetectionResult(
        detected=True,
        kind=best_kind,
        confidence=conf,
        spatial_score=round(best_spatial, 4),
        gradient_score=round(best_grad, 4),
        variance_score=round(best_var, 4),
        variant=best_variant,
        region="bottom-right",
        method="three_stage_ncc_read_only",
        duration_ms=elapsed_ms,
        box=best_box,
        frames_sampled=1,
        evidence=EvidenceItem(
            source="visible_watermark",
            field=best_kind,
            value=(
                f"Detected in bottom-right region (3-stage NCC score: {conf:.2f}, "
                f"profile: {best_variant})"
            ),
            strength="unsigned",
        ),
    )


def extract_image_technical_properties(path: Path, mime: str) -> dict[str, Any]:
    with Image.open(path) as img:
        width, height = img.size
        gcd = math.gcd(width, height) if width and height else 1
        aspect_ratio = f"{width // gcd}:{height // gcd}" if width and height else "unknown"
        icc_bytes = img.info.get("icc_profile")
        compression = img.info.get("compression")
        return {
            "kind": "image",
            "width": width,
            "height": height,
            "aspect_ratio": aspect_ratio,
            "color_space": img.mode,
            "bit_depth": _MODE_BIT_DEPTH.get(img.mode, 24),
            "format": img.format or mime,
            "compression": str(compression) if compression else "standard",
            "has_icc_profile": bool(icc_bytes),
            "icc_profile_bytes": len(icc_bytes) if isinstance(icc_bytes, (bytes, bytearray)) else 0,
        }


def analyze_image(path: Path, mime: str) -> tuple[WatermarkDetectionResult, dict[str, Any]]:
    tech = extract_image_technical_properties(path, mime)
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        # Fallback through Pillow for BMP/TIFF variants OpenCV might skip
        with Image.open(path) as pil_img:
            gray = np.array(pil_img.convert("L"))
        wm = detect_watermark_three_stage(gray)
    else:
        wm = detect_watermark_three_stage(img)
    return wm, tech
