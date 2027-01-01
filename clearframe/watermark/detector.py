from __future__ import annotations

import math
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageOps

try:
    import cv2  # type: ignore[import-not-found]
    import numpy as np  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover
    cv2 = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]


@dataclass(frozen=True)
class WatermarkProfile:
    """Geometry and nominal alpha profile for a known bottom-right corner mark."""

    name: str
    label: str
    size: int
    margin_x: int
    margin_y: int
    nominal_alpha: float
    min_width: int = 0
    min_height: int = 0


CANONICAL_PROFILES: tuple[WatermarkProfile, ...] = (
    WatermarkProfile(
        name="gemini_large_96",
        label="Large Corner Sparkle (96x96)",
        size=96,
        margin_x=64,
        margin_y=64,
        nominal_alpha=0.51,
        min_width=1025,
        min_height=1025,
    ),
    WatermarkProfile(
        name="gemini_small_48",
        label="Standard Corner Sparkle (48x48)",
        size=48,
        margin_x=32,
        margin_y=32,
        nominal_alpha=0.51,
        min_width=0,
        min_height=0,
    ),
    WatermarkProfile(
        name="gemini_compact_40",
        label="Compact Corner Sparkle (40x40)",
        size=40,
        margin_x=24,
        margin_y=24,
        nominal_alpha=0.45,
        min_width=0,
        min_height=0,
    ),
)


@dataclass
class DetectionResult:
    """Structured evidence produced by visible corner watermark inspection."""

    detected: bool
    marker_type: str
    profile: str
    confidence: float
    threshold: float
    region: tuple[int, int, int, int] | None
    spatial_score: float
    gradient_score: float
    evidence: list[str] = field(default_factory=list)
    recommendation: str = ""
    inconclusive_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "detected": self.detected,
            "marker_type": self.marker_type,
            "profile": self.profile,
            "confidence": round(self.confidence, 4),
            "threshold": round(self.threshold, 4),
            "region": list(self.region) if self.region is not None else None,
            "region_str": (f"{self.region[0]},{self.region[1]},{self.region[2]},{self.region[3]}")
            if self.region is not None
            else None,
            "spatial_score": round(self.spatial_score, 4),
            "gradient_score": round(self.gradient_score, 4),
            "evidence": self.evidence,
            "recommendation": self.recommendation,
            "inconclusive_reason": self.inconclusive_reason,
        }


def make_sparkle_alpha_template(size: int, peak_alpha: float = 0.52) -> Any:
    """Generate a smooth 4-point astroid/sparkle alpha map in [0, peak_alpha]."""
    half = (size - 1) / 2.0
    if np is not None:
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
        nx = np.abs((xx - half) / max(1.0, half))
        ny = np.abs((yy - half) / max(1.0, half))
        dist = np.power(nx, 0.62) + np.power(ny, 0.62)
        # Soft feather across the astroid boundary to match anti-aliased stamps
        alpha = np.clip((1.02 - dist) / 0.12, 0.0, 1.0) * float(peak_alpha)
        return alpha

    # Pure-Python list fallback
    tpl: list[float] = []
    for yy_i in range(size):
        ny = abs((yy_i - half) / max(1.0, half))
        for xx_i in range(size):
            nx = abs((xx_i - half) / max(1.0, half))
            d = (nx**0.62) + (ny**0.62)
            a = max(0.0, min(1.0, (1.02 - d) / 0.12)) * peak_alpha
            tpl.append(a)
    return tpl


def _ncc_and_gradient_numpy(patch_luma: Any, tpl: Any) -> tuple[float, float]:
    """Compute centered patch NCC and edge gradient magnitude correlation."""
    p = patch_luma.astype(np.float32)
    t = tpl.astype(np.float32)

    p_c = p - float(np.mean(p))
    t_c = t - float(np.mean(t))
    denom = float(np.sqrt(np.sum(p_c * p_c) * np.sum(t_c * t_c)))
    spatial = float(np.sum(p_c * t_c) / denom) if denom > 1e-6 else 0.0

    # Gradient magnitude correlation around sparkle contours
    gx_p = np.diff(p, axis=1, prepend=p[:, :1])
    gy_p = np.diff(p, axis=0, prepend=p[:1, :])
    gx_t = np.diff(t, axis=1, prepend=t[:, :1])
    gy_t = np.diff(t, axis=0, prepend=t[:1, :])
    mag_p = np.sqrt(gx_p * gx_p + gy_p * gy_p)
    mag_t = np.sqrt(gx_t * gx_t + gy_t * gy_t)
    mp_c = mag_p - float(np.mean(mag_p))
    mt_c = mag_t - float(np.mean(mag_t))
    g_denom = float(np.sqrt(np.sum(mp_c * mp_c) * np.sum(mt_c * mt_c)))
    grad = float(np.sum(mp_c * mt_c) / g_denom) if g_denom > 1e-6 else 0.0

    return max(-1.0, min(1.0, spatial)), max(-1.0, min(1.0, grad))


def _score_candidate(spatial: float, grad: float) -> float:
    raw = max(0.0, min(1.0, 0.58 * max(0.0, spatial) + 0.42 * max(0.0, grad)))
    # Require distinct sparkle contour gradient unless spatial NCC is overwhelmingly high
    if grad < 0.16 and spatial < 0.88:
        return min(raw, 0.22)
    return raw


def _parse_region_box(region_str: str, width: int, height: int) -> tuple[int, int, int, int] | None:
    parts = [p.strip() for p in region_str.split(",") if p.strip()]
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        rx, ry, rw, rh = (int(p) for p in parts)
        if rw >= 8 and rh >= 8 and rx >= 0 and ry >= 0 and rx + rw <= width and ry + rh <= height:
            return (rx, ry, rw, rh)
    return None


def detect_image_watermark(
    image_path: Path,
    threshold: float = 0.25,
    region_override: str = "",
) -> DetectionResult:
    """Detect candidate visible corner watermark and report structured evidence."""
    if not image_path.is_file():
        return DetectionResult(
            detected=False,
            marker_type="none",
            profile="unknown",
            confidence=0.0,
            threshold=threshold,
            region=None,
            spatial_score=0.0,
            gradient_score=0.0,
            evidence=["Input image file does not exist."],
            recommendation="Verify the input file path before inspection.",
            inconclusive_reason="Missing input file.",
        )

    try:
        with Image.open(image_path) as raw:
            oriented = ImageOps.exif_transpose(raw)
            w, h = oriented.size
            if w < 64 or h < 64:
                return DetectionResult(
                    detected=False,
                    marker_type="none",
                    profile="too_small",
                    confidence=0.0,
                    threshold=threshold,
                    region=None,
                    spatial_score=0.0,
                    gradient_score=0.0,
                    evidence=[f"Image dimensions ({w}x{h}) are too small for corner mark scoring."],
                    recommendation="Use Enhance Only mode for small thumbnails/icons.",
                    inconclusive_reason="Image dimensions below 64x64 minimum.",
                )
            gray = oriented.convert("L")
    except Exception as exc:
        return DetectionResult(
            detected=False,
            marker_type="none",
            profile="unreadable",
            confidence=0.0,
            threshold=threshold,
            region=None,
            spatial_score=0.0,
            gradient_score=0.0,
            evidence=[f"Unable to decode image pixels ({exc})."],
            recommendation="Verify the image is a valid, uncorrupted file.",
            inconclusive_reason=f"Image decode failed: {exc}",
        )

    explicit_box = _parse_region_box(region_override, w, h) if region_override else None

    if np is None:
        # Lightweight pure-Python fallback
        candidates = (
            [("custom_region", explicit_box)]
            if explicit_box
            else [
                (
                    p.name,
                    (w - p.margin_x - p.size, h - p.margin_y - p.size, p.size, p.size),
                )
                for p in CANONICAL_PROFILES
                if w >= p.margin_x + p.size and h >= p.margin_y + p.size
            ]
        )
        best_score = -1.0
        best_name = "none"
        best_box: tuple[int, int, int, int] | None = None
        for pname, box in candidates:
            rx, ry, rw, rh = box
            crop = gray.crop((rx, ry, rx + rw, ry + rh))
            blurred = crop.filter(ImageFilter.GaussianBlur(radius=max(6, rw // 4)))
            p_vals = list(getattr(crop, "get_flattened_data", crop.getdata)())
            b_vals = list(getattr(blurred, "get_flattened_data", blurred.getdata)())
            diff = [p_vals[i] - b_vals[i] for i in range(len(p_vals))]
            tpl = make_sparkle_alpha_template(rw)
            dm = sum(diff) / len(diff)
            tm = sum(tpl) / len(tpl)
            num = sum((d - dm) * (t - tm) for d, t in zip(diff, tpl, strict=True))
            den = math.sqrt(sum((d - dm) ** 2 for d in diff) * sum((t - tm) ** 2 for t in tpl))
            score = num / den if den > 1e-6 else 0.0
            if score > best_score:
                best_score = score
                best_name = pname
                best_box = box

        conf = max(0.0, min(1.0, best_score))
        detected = conf >= threshold and best_box is not None
        return _build_detection_result(
            detected=detected,
            profile_name=best_name,
            region=best_box,
            spatial=best_score,
            grad=0.0,
            confidence=conf,
            threshold=threshold,
            w=w,
            h=h,
        )

    gray_arr = np.array(gray, dtype=np.float32)

    best_conf = -1.0
    best_spatial = 0.0
    best_grad = 0.0
    best_profile = "none"
    best_region: tuple[int, int, int, int] | None = None
    tpl_cache: dict[int, Any] = {}

    def _eval_candidate(pname: str, box: tuple[int, int, int, int]) -> None:
        nonlocal best_conf, best_spatial, best_grad, best_profile, best_region
        rx, ry, rw, rh = box
        patch = gray_arr[ry : ry + rh, rx : rx + rw]
        key = rw if rw == rh else 0
        if key == 0 and cv2 is not None:
            tpl = cv2.resize(
                make_sparkle_alpha_template(48),
                (rw, rh),
                interpolation=cv2.INTER_LINEAR,
            )
        else:
            sz_k = key or min(rw, rh)
            if sz_k not in tpl_cache:
                tpl_cache[sz_k] = make_sparkle_alpha_template(sz_k)
            tpl = tpl_cache[sz_k][:rh, :rw]

        spatial, grad = _ncc_and_gradient_numpy(patch, tpl)
        conf = _score_candidate(spatial, grad)
        if conf > best_conf:
            best_conf = conf
            best_spatial = spatial
            best_grad = grad
            best_profile = pname
            best_region = box

    if explicit_box is not None:
        _eval_candidate("custom_region", explicit_box)
    else:
        for prof in CANONICAL_PROFILES:
            if w < prof.min_width or h < prof.min_height:
                continue
            bx = w - prof.margin_x - prof.size
            by = h - prof.margin_y - prof.size
            if bx < 0 or by < 0:
                continue
            for dy in (-4, 0, 4):
                for dx in (-4, 0, 4):
                    cx = max(0, min(w - prof.size, bx + dx))
                    cy = max(0, min(h - prof.size, by + dy))
                    _eval_candidate(prof.name, (cx, cy, prof.size, prof.size))

        # Corner-constrained multi-scale search handles resized or proportional exports
        if cv2 is not None:
            for sz in (32, 36, 40, 44, 48, 56, 64, 72, 96):
                max_m = max(8, int(round(sz * 1.45)))
                min_m = max(4, int(round(sz * 0.25)))
                x0 = max(0, w - sz - max_m)
                y0 = max(0, h - sz - max_m)
                x1 = max(x0 + sz + 1, w - min_m)
                y1 = max(y0 + sz + 1, h - min_m)
                roi = gray_arr[y0:y1, x0:x1]
                if roi.shape[0] < sz or roi.shape[1] < sz:
                    continue
                if sz not in tpl_cache:
                    tpl_cache[sz] = make_sparkle_alpha_template(sz)
                res = cv2.matchTemplate(roi, tpl_cache[sz], cv2.TM_CCOEFF_NORMED)
                _, _max_v, _, max_loc = cv2.minMaxLoc(res)
                _eval_candidate(f"adaptive_{sz}", (x0 + max_loc[0], y0 + max_loc[1], sz, sz))

    detected = best_conf >= threshold and best_region is not None
    return _build_detection_result(
        detected=detected,
        profile_name=best_profile,
        region=best_region,
        spatial=best_spatial,
        grad=best_grad,
        confidence=max(0.0, best_conf),
        threshold=threshold,
        w=w,
        h=h,
    )


def _build_detection_result(
    *,
    detected: bool,
    profile_name: str,
    region: tuple[int, int, int, int] | None,
    spatial: float,
    grad: float,
    confidence: float,
    threshold: float,
    w: int,
    h: int,
) -> DetectionResult:
    reg_desc = f"{region[0]},{region[1]},{region[2]},{region[3]}" if region else "none"
    evidence = [
        f"Image dimensions: {w}x{h} px",
        f"Best candidate region: ({reg_desc}) using profile '{profile_name}'",
        f"Normalized cross-correlation (spatial): {spatial:.3f}; gradient alignment: {grad:.3f}",
        f"Confidence {confidence:.2f} vs threshold {threshold:.2f}",
    ]
    if detected:
        return DetectionResult(
            detected=True,
            marker_type="visible-corner-sparkle-candidate",
            profile=profile_name,
            confidence=confidence,
            threshold=threshold,
            region=region,
            spatial_score=spatial,
            gradient_score=grad,
            evidence=evidence,
            recommendation=(
                "Candidate visible corner sparkle mark exceeds threshold. "
                "Verify you own or are authorized to edit this asset before running cleanup."
            ),
            inconclusive_reason=None,
        )

    return DetectionResult(
        detected=False,
        marker_type="none",
        profile=profile_name,
        confidence=confidence,
        threshold=threshold,
        region=region,
        spatial_score=spatial,
        gradient_score=grad,
        evidence=evidence,
        recommendation=(
            "Detection is below confidence threshold; media will not be altered automatically. "
            "Use Enhance Only mode for scaling/clarity, or specify a custom region if an "
            "authorized visible corner mark is present."
        ),
        inconclusive_reason=(
            f"Candidate score {confidence:.2f} is below required confidence threshold "
            f"{threshold:.2f}."
        ),
    )


def detect_video_watermark(
    video_path: Path,
    threshold: float = 0.25,
) -> DetectionResult:
    """Inspect bottom-right corner across sampled video frames for stationary marks."""
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin or not video_path.is_file():
        return DetectionResult(
            detected=False,
            marker_type="none",
            profile="unavailable",
            confidence=0.0,
            threshold=threshold,
            region=None,
            spatial_score=0.0,
            gradient_score=0.0,
            evidence=["FFmpeg/FFprobe unavailable for multi-frame corner inspection."],
            recommendation="Install FFmpeg & FFprobe to inspect video corner watermarks.",
            inconclusive_reason="Missing FFmpeg/FFprobe.",
        )

    probe = subprocess.run(  # noqa: S603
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
            str(video_path),
        ],
        capture_output=True,
        text=True,
        timeout=10,
        shell=False,
        check=False,
    )
    if probe.returncode != 0 or not probe.stdout.strip():
        return DetectionResult(
            detected=False,
            marker_type="none",
            profile="unprobed",
            confidence=0.0,
            threshold=threshold,
            region=None,
            spatial_score=0.0,
            gradient_score=0.0,
            evidence=["Unable to read video stream dimensions via FFprobe."],
            recommendation="Verify the video stream is valid.",
            inconclusive_reason="FFprobe returned no video stream dimensions.",
        )

    parts = [p for line in probe.stdout.strip().splitlines() for p in line.split(",") if p]
    if len(parts) < 2:
        return DetectionResult(
            detected=False,
            marker_type="none",
            profile="unprobed",
            confidence=0.0,
            threshold=threshold,
            region=None,
            spatial_score=0.0,
            gradient_score=0.0,
            evidence=["FFprobe output lacked width/height."],
            recommendation="Verify the video stream is valid.",
            inconclusive_reason="Incomplete stream metadata.",
        )

    w, h = int(parts[0]), int(parts[1])
    dur = float(parts[2]) if len(parts) > 2 else 5.0
    if w < 160 or h < 160:
        return DetectionResult(
            detected=False,
            marker_type="none",
            profile="too_small",
            confidence=0.0,
            threshold=threshold,
            region=None,
            spatial_score=0.0,
            gradient_score=0.0,
            evidence=[f"Video dimensions ({w}x{h}) are below 160x160 corner scan minimum."],
            recommendation="Use Enhance Only mode for tiny clips.",
            inconclusive_reason="Video resolution too small.",
        )

    cw = min(w, max(240, int(w * 0.25)))
    ch = min(h, max(200, int(h * 0.32)))
    ox, oy = w - cw, h - ch
    sample_fps = max(0.5, min(2.0, 10.0 / max(1.0, dur)))

    extract = subprocess.run(  # noqa: S603
        [
            ffmpeg_bin,
            "-v",
            "quiet",
            "-i",
            str(video_path),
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
    frame_bytes = cw * ch
    n_frames = len(raw) // frame_bytes if frame_bytes > 0 else 0
    if extract.returncode != 0 or n_frames < 3:
        return DetectionResult(
            detected=False,
            marker_type="none",
            profile="insufficient_frames",
            confidence=0.0,
            threshold=threshold,
            region=None,
            spatial_score=0.0,
            gradient_score=0.0,
            evidence=[f"Sampled {n_frames} frame(s); need >= 3 for temporal persistence scoring."],
            recommendation="Use pinned video engine auto mode or specify a custom corner region.",
            inconclusive_reason="Fewer than 3 video frames available for temporal analysis.",
        )

    if np is not None:
        frames = np.frombuffer(raw[: n_frames * frame_bytes], dtype=np.uint8).reshape(
            (n_frames, ch, cw)
        )
        rad = max(14, min(w, h) // 36) | 1
        diffs = []
        for idx in range(n_frames):
            f_f = frames[idx].astype(np.float32)
            if cv2 is not None:
                bl = cv2.GaussianBlur(f_f, (rad * 2 + 1, rad * 2 + 1), rad / 2.0)
            else:
                pil_f = Image.fromarray(frames[idx], mode="L")
                bl = np.array(
                    pil_f.filter(ImageFilter.GaussianBlur(radius=rad)),
                    dtype=np.float32,
                )
            diffs.append(np.maximum(0.0, f_f - bl))
        stack = np.stack(diffs, axis=0)
        stat_map = np.quantile(stack, 0.25, axis=0)
        if float(np.max(stat_map)) < 5.0:
            return DetectionResult(
                detected=False,
                marker_type="none",
                profile="clean_corner",
                confidence=0.0,
                threshold=threshold,
                region=None,
                spatial_score=0.0,
                gradient_score=0.0,
                evidence=[
                    f"Analyzed {n_frames} frames in bottom-right ({cw}x{ch}) ROI.",
                    "No stationary high-pass corner overlay found (max delta < 5.0).",
                ],
                recommendation="Corner appears clean; use Enhance Only mode for scaling/clarity.",
                inconclusive_reason="No stationary bright corner artifact detected across frames.",
            )

        best_ncc = -1.0
        best_box: tuple[int, int, int, int] | None = None
        best_size = 0
        # Locate brightest static cluster
        py, px = np.unravel_index(
            np.argmax(stat_map[16 : ch - 16, 16 : cw - 16]), (ch - 32, cw - 32)
        )
        py += 16
        px += 16
        for sz in (36, 40, 44, 48, 52, 56, 64, 72, 96):
            if sz > cw - 32 or sz > ch - 32:
                continue
            tpl = make_sparkle_alpha_template(sz)
            for dy0 in (-2, 0, 2):
                for dx0 in (-2, 0, 2):
                    lx = int(px - sz // 2 + dx0)
                    ly = int(py - sz // 2 + dy0)
                    if lx < 0 or ly < 0 or lx + sz > cw or ly + sz > ch:
                        continue
                    patch = stat_map[ly : ly + sz, lx : lx + sz]
                    spatial, _ = _ncc_and_gradient_numpy(patch, tpl)
                    if spatial > best_ncc:
                        best_ncc = spatial
                        best_size = sz
                        best_box = (ox + lx, oy + ly, sz, sz)

        conf = max(0.0, min(1.0, best_ncc))
        detected = conf >= max(threshold, 0.50) and best_box is not None
        return DetectionResult(
            detected=detected,
            marker_type="visible-corner-diamond-candidate" if detected else "none",
            profile=f"temporal_diamond_{best_size}" if best_size else "clean_corner",
            confidence=conf,
            threshold=max(threshold, 0.50),
            region=best_box,
            spatial_score=best_ncc,
            gradient_score=0.0,
            evidence=[
                f"Analyzed {n_frames} frames ({w}x{h}) bottom-right ROI",
                f"Temporal static overlay correlation: {best_ncc:.3f} (size {best_size}px)",
            ],
            recommendation=(
                "Stationary bottom-right diamond overlay detected; pinned video engine ready."
                if detected
                else "No high-confidence static diamond found; video engine may try Veo text "
                "or Snap fallback profiles if configured."
            ),
            inconclusive_reason=None
            if detected
            else f"Temporal NCC {conf:.2f} below video threshold {max(threshold, 0.50):.2f}.",
        )

    return DetectionResult(
        detected=False,
        marker_type="none",
        profile="numpy_unavailable",
        confidence=0.0,
        threshold=threshold,
        region=None,
        spatial_score=0.0,
        gradient_score=0.0,
        evidence=["NumPy unavailable for multi-frame video corner inspection."],
        recommendation="Use pinned video engine directly.",
        inconclusive_reason="NumPy not available.",
    )
