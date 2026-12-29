import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import cv2
import numpy as np

from app.core.config import Settings
from app.models.schemas import EvidenceItem

WatermarkKind = Literal["gemini_watermark", "veo_watermark"]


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
    box: WatermarkBox | None = None
    frames_sampled: int = 0
    evidence: EvidenceItem | None = None


def build_gemini_star_template(size: int = 48) -> np.ndarray:
    """Build a canonical 4-pointed concave astroid star template (Gemini sparkle)."""
    canvas = np.zeros((size, size), dtype=np.float32)
    coords = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    yy, xx = np.meshgrid(coords, coords)
    # Superellipse / astroid with p=0.46 produces four crisp tapered arms and deep concave gaps
    dist = np.power(np.abs(xx), 0.46) + np.power(np.abs(yy), 0.46)
    mask = dist <= 0.88
    canvas[mask] = 1.0
    # Soft feathering edge matching rendered alpha blending
    canvas = cv2.GaussianBlur(canvas, (3, 3), 0.6)
    return (canvas * 255.0).astype(np.float32)


def build_veo_wordmark_template(width: int = 84, height: int = 34) -> np.ndarray:
    """Build a canonical 'Veo' visible badge/wordmark template."""
    canvas = np.zeros((height, width), dtype=np.uint8)
    # Crisp "Veo" glyph rendering on uint8 canvas, then convert to float32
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


def _star_concavity_ratio(patch: np.ndarray) -> float:
    """Verify the candidate patch has brighter cardinal arms than diagonal quadrant gaps.

    Prevents solid circles, squares, or uniform blobs from scoring as a 4-pointed star.
    """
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


def _match_in_bottom_right(
    gray: np.ndarray,
    frame_index: int | None = None,
) -> WatermarkDetectionResult:
    img_h, img_w = gray.shape[:2]
    if img_h < 48 or img_w < 48:
        return WatermarkDetectionResult(detected=False, frames_sampled=1)

    roi_x = int(img_w * 0.68)
    roi_y = int(img_h * 0.68)
    roi = gray[roi_y:img_h, roi_x:img_w].astype(np.float32)
    roi_h, roi_w = roi.shape[:2]

    best_kind: WatermarkKind | None = None
    best_score = 0.0
    best_box: WatermarkBox | None = None

    # 1. Check Veo wordmark across practical corner scales
    base_veo = build_veo_wordmark_template()
    for scale in (0.65, 0.85, 1.0, 1.25, 1.5, 1.8):
        tw = int(round(base_veo.shape[1] * scale))
        th = int(round(base_veo.shape[0] * scale))
        if tw >= roi_w or th >= roi_h or tw < 24 or th < 12:
            continue
        tmpl = cv2.resize(base_veo, (tw, th), interpolation=cv2.INTER_AREA)
        res = cv2.matchTemplate(roi, tmpl, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val >= 0.78 and max_val > best_score:
            patch = roi[max_loc[1] : max_loc[1] + th, max_loc[0] : max_loc[0] + tw]
            if float(np.std(patch)) > 12.0:
                best_score = float(max_val)
                best_kind = "veo_watermark"
                best_box = WatermarkBox(
                    x=roi_x + int(max_loc[0]),
                    y=roi_y + int(max_loc[1]),
                    width=tw,
                    height=th,
                    image_width=img_w,
                    image_height=img_h,
                    frame_index=frame_index,
                )

    # 2. Check Gemini 4-pointed star across corner scales
    base_star = build_gemini_star_template(48)
    for target_size in (18, 24, 30, 36, 44, 56, 72):
        if target_size >= roi_w or target_size >= roi_h:
            continue
        tmpl = cv2.resize(base_star, (target_size, target_size), interpolation=cv2.INTER_AREA)
        res = cv2.matchTemplate(roi, tmpl, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val >= 0.76 and max_val > best_score:
            patch = roi[
                max_loc[1] : max_loc[1] + target_size, max_loc[0] : max_loc[0] + target_size
            ]
            concavity = _star_concavity_ratio(patch)
            if float(np.std(patch)) > 10.0 and concavity >= 0.25:
                best_score = float(max_val)
                best_kind = "gemini_watermark"
                best_box = WatermarkBox(
                    x=roi_x + int(max_loc[0]),
                    y=roi_y + int(max_loc[1]),
                    width=target_size,
                    height=target_size,
                    image_width=img_w,
                    image_height=img_h,
                    frame_index=frame_index,
                )

    if best_kind is None or best_box is None:
        return WatermarkDetectionResult(detected=False, frames_sampled=1)

    conf = round(min(1.0, max(0.0, best_score)), 4)
    return WatermarkDetectionResult(
        detected=True,
        kind=best_kind,
        confidence=conf,
        box=best_box,
        frames_sampled=1,
        evidence=EvidenceItem(
            source="visible_watermark",
            field=best_kind,
            value=f"Detected in bottom-right region (template match score: {conf:.2f})",
            strength="unsigned",
        ),
    )


def detect_visible_watermark_image(path: Path) -> WatermarkDetectionResult:
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return WatermarkDetectionResult(detected=False, frames_sampled=0)
    return _match_in_bottom_right(img, frame_index=None)


def detect_visible_watermark_video(
    path: Path,
    settings: Settings,
    max_frames: int = 4,
) -> WatermarkDetectionResult:
    ffmpeg_path = shutil.which(settings.ffmpeg_bin)
    if not ffmpeg_path:
        return WatermarkDetectionResult(detected=False, frames_sampled=0)

    with tempfile.TemporaryDirectory(prefix="provlog_frames_") as tmp_dir:
        out_pattern = str(Path(tmp_dir) / "frame_%02d.png")
        try:
            subprocess.run(  # noqa: S603
                [
                    ffmpeg_path,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    str(path),
                    "-vf",
                    "fps=1",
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
            return WatermarkDetectionResult(detected=False, frames_sampled=0)

        frame_files = sorted(Path(tmp_dir).glob("frame_*.png"))
        if not frame_files:
            return WatermarkDetectionResult(detected=False, frames_sampled=0)

        best: WatermarkDetectionResult | None = None
        for idx, frame_path in enumerate(frame_files):
            gray = cv2.imread(str(frame_path), cv2.IMREAD_GRAYSCALE)
            if gray is None:
                continue
            res = _match_in_bottom_right(gray, frame_index=idx)
            if res.detected and (best is None or res.confidence > best.confidence):
                best = res

        if best is not None:
            return WatermarkDetectionResult(
                detected=True,
                kind=best.kind,
                confidence=best.confidence,
                box=best.box,
                frames_sampled=len(frame_files),
                evidence=best.evidence,
            )

        return WatermarkDetectionResult(detected=False, frames_sampled=len(frame_files))


def detect_visible_watermark(
    path: Path,
    mime: str,
    settings: Settings,
) -> WatermarkDetectionResult:
    if mime.startswith("video/"):
        return detect_visible_watermark_video(path, settings)
    return detect_visible_watermark_image(path)
