from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageOps

try:
    import cv2  # type: ignore[import-not-found]
    import numpy as np  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover
    cv2 = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]

from clearframe.watermark.detector import make_sparkle_alpha_template


@dataclass(frozen=True)
class RestorationOutput:
    """Result and post-restoration validation diagnostics."""

    method: str
    region: tuple[int, int, int, int]
    estimated_alpha: float
    residual_ratio: float
    edge_continuity: float
    validated: bool
    notes: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "region": list(self.region),
            "estimated_alpha": round(self.estimated_alpha, 4),
            "residual_ratio": round(self.residual_ratio, 4),
            "edge_continuity": round(self.edge_continuity, 4),
            "validated": self.validated,
            "notes": self.notes,
        }


def _estimate_effective_alpha(patch_rgb: Any, norm_template: Any) -> float:
    """Estimate effective overlay opacity from luminance rise over the sparkle core."""
    if np is None:
        return 0.50
    luma = (
        0.299 * patch_rgb[:, :, 0] + 0.587 * patch_rgb[:, :, 1] + 0.114 * patch_rgb[:, :, 2]
    ).astype(np.float32)
    t_norm = norm_template / max(1e-5, float(np.max(norm_template)))
    fg_mask = t_norm > 0.65
    bg_mask = t_norm < 0.08
    if int(np.sum(fg_mask)) < 8 or int(np.sum(bg_mask)) < 16:
        return 0.50
    bg_mean = float(np.median(luma[bg_mask]))
    fg_mean = float(np.median(luma[fg_mask]))
    delta = max(0.0, fg_mean - bg_mean)
    # Solve delta = alpha * (255 - bg_mean) for a bright white watermark stamp
    denom = max(24.0, 255.0 - bg_mean)
    alpha = delta / denom
    return max(0.18, min(0.82, alpha))


def apply_reverse_alpha_blend(
    img: Image.Image,
    region: tuple[int, int, int, int],
    alpha_override: float | None = None,
) -> tuple[Image.Image, float]:
    """Invert linear alpha blending: original = (watermarked - alpha * W) / (1 - alpha)."""
    rx, ry, rw, rh = region
    if np is None:
        # Smooth fallback when NumPy is unavailable
        patch = img.crop((rx, ry, rx + rw, ry + rh)).filter(ImageFilter.GaussianBlur(radius=2.0))
        out = img.copy()
        out.paste(patch, (rx, ry))
        return out, 0.50

    has_alpha = img.mode == "RGBA"
    rgb_img = img.convert("RGB")
    arr = np.array(rgb_img, dtype=np.float32)
    patch = arr[ry : ry + rh, rx : rx + rw, :]

    base_tpl = make_sparkle_alpha_template(max(rw, rh), peak_alpha=1.0)
    if rw != rh and cv2 is not None:
        t_norm = cv2.resize(base_tpl, (rw, rh), interpolation=cv2.INTER_LINEAR)
    else:
        t_norm = base_tpl[:rh, :rw]

    est_alpha = (
        max(0.12, min(0.85, float(alpha_override)))
        if alpha_override is not None
        else _estimate_effective_alpha(patch, t_norm)
    )

    alpha_map = np.clip(t_norm * est_alpha, 0.0, 0.88)[:, :, None]
    # Bright white stamp assumption (W = 255.0)
    inv = (patch - alpha_map * 255.0) / np.maximum(0.12, 1.0 - alpha_map)
    inv = np.clip(inv, 0.0, 255.0)

    # Edge-aware subtle cleanup strictly inside the watermark mask to suppress JPEG blocking
    if cv2 is not None:
        inv_u8 = inv.astype(np.uint8)
        smooth_u8 = cv2.bilateralFilter(inv_u8, d=5, sigmaColor=22, sigmaSpace=22).astype(
            np.float32
        )
        mask_blend = np.clip(t_norm * 0.55, 0.0, 0.55)[:, :, None]
        inv = inv * (1.0 - mask_blend) + smooth_u8 * mask_blend

    # Soft blend with original outside core mask to prevent hard box seams
    feather = np.clip(t_norm * 1.35, 0.0, 1.0)[:, :, None]
    restored_patch = np.clip(patch * (1.0 - feather) + inv * feather, 0.0, 255.0)

    out_arr = arr.copy()
    out_arr[ry : ry + rh, rx : rx + rw, :] = restored_patch
    out_rgb = Image.fromarray(out_arr.astype(np.uint8), mode="RGB")
    if has_alpha:
        rgba = out_rgb.convert("RGBA")
        rgba.putalpha(img.getchannel("A"))
        return rgba, est_alpha
    return out_rgb, est_alpha


def apply_inpainting(
    img: Image.Image,
    region: tuple[int, int, int, int],
    method: str = "telea",
    radius: int = 5,
) -> Image.Image:
    """Restore a visible corner mark region using OpenCV Telea or Navier-Stokes inpainting."""
    rx, ry, rw, rh = region
    if cv2 is None or np is None:
        out = img.copy()
        crop = out.crop((rx, ry, rx + rw, ry + rh)).filter(ImageFilter.MedianFilter(size=5))
        out.paste(crop, (rx, ry))
        return out

    has_alpha = img.mode == "RGBA"
    rgb_arr = np.array(img.convert("RGB"), dtype=np.uint8)
    mask = np.zeros((rgb_arr.shape[0], rgb_arr.shape[1]), dtype=np.uint8)

    tpl = make_sparkle_alpha_template(max(rw, rh), peak_alpha=1.0)
    if rw != rh:
        tpl = cv2.resize(tpl, (rw, rh), interpolation=cv2.INTER_LINEAR)
    sub_mask = ((tpl[:rh, :rw] > 0.16) * 255).astype(np.uint8)
    sub_mask = cv2.dilate(sub_mask, np.ones((3, 3), dtype=np.uint8), iterations=1)
    mask[ry : ry + rh, rx : rx + rw] = sub_mask

    bgr = cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2BGR)
    flag = cv2.INPAINT_NS if method == "ns" else cv2.INPAINT_TELEA
    repaired_bgr = cv2.inpaint(bgr, mask, float(max(1, min(25, radius))), flag)
    repaired_rgb = cv2.cvtColor(repaired_bgr, cv2.COLOR_BGR2RGB)

    out_rgb = Image.fromarray(repaired_rgb, mode="RGB")
    if has_alpha:
        rgba = out_rgb.convert("RGBA")
        rgba.putalpha(img.getchannel("A"))
        return rgba
    return out_rgb


def validate_restoration(
    before_img: Image.Image,
    after_img: Image.Image,
    region: tuple[int, int, int, int],
) -> tuple[float, float, bool]:
    """Measure residual energy ratio and border edge continuity around restored box."""
    rx, ry, rw, rh = region
    if np is None:
        return 0.0, 1.0, True

    b_arr = np.array(before_img.convert("L"), dtype=np.float32)
    a_arr = np.array(after_img.convert("L"), dtype=np.float32)
    h, w = a_arr.shape

    patch_b = b_arr[ry : ry + rh, rx : rx + rw]
    patch_a = a_arr[ry : ry + rh, rx : rx + rw]

    gx_b = np.diff(patch_b, axis=1, prepend=patch_b[:, :1])
    gy_b = np.diff(patch_b, axis=0, prepend=patch_b[:1, :])
    e_b = float(np.mean(np.sqrt(gx_b * gx_b + gy_b * gy_b)))

    gx_a = np.diff(patch_a, axis=1, prepend=patch_a[:, :1])
    gy_a = np.diff(patch_a, axis=0, prepend=patch_a[:1, :])
    e_a = float(np.mean(np.sqrt(gx_a * gx_a + gy_a * gy_a)))
    residual_ratio = e_a / max(1.0, e_b)

    # Compare border ring gradient vs restored interior gradient
    pad = 6
    x0, y0 = max(0, rx - pad), max(0, ry - pad)
    x1, y1 = min(w, rx + rw + pad), min(h, ry + rh + pad)
    ring = a_arr[y0:y1, x0:x1]
    rgx = np.diff(ring, axis=1, prepend=ring[:, :1])
    rgy = np.diff(ring, axis=0, prepend=ring[:1, :])
    e_ring = float(np.mean(np.sqrt(rgx * rgx + rgy * rgy)))
    continuity = max(0.0, min(1.0, 1.0 - abs(e_a - e_ring) / max(8.0, e_ring + e_a)))
    validated = continuity >= 0.35
    return residual_ratio, continuity, validated


def save_restored_image_atomic(
    img: Image.Image,
    source_path: Path,
    output_path: Path,
) -> None:
    """Save image atomically via temp file in output directory, preserving ICC profile."""
    icc = None
    with Image.open(source_path) as orig:
        icc = orig.info.get("icc_profile")

    tmp_path = output_path.with_name(f".{output_path.stem}.tmp{output_path.suffix}")
    ext = output_path.suffix.lower()
    save_kwargs: dict[str, Any] = {}
    if icc:
        save_kwargs["icc_profile"] = icc

    oriented = ImageOps.exif_transpose(img)
    if ext in {".jpg", ".jpeg"}:
        if oriented.mode != "RGB":
            oriented = oriented.convert("RGB")
        oriented.save(
            tmp_path,
            format="JPEG",
            quality=95,
            subsampling=0,
            optimize=True,
            **save_kwargs,
        )
    elif ext == ".webp":
        if oriented.mode not in {"RGB", "RGBA"}:
            oriented = oriented.convert("RGBA" if "A" in oriented.getbands() else "RGB")
        oriented.save(tmp_path, format="WEBP", quality=94, method=6, **save_kwargs)
    elif ext == ".bmp":
        if oriented.mode != "RGB":
            oriented = oriented.convert("RGB")
        oriented.save(tmp_path, format="BMP")
    else:
        oriented.save(tmp_path, format="PNG", optimize=True, **save_kwargs)

    tmp_path.replace(output_path)
