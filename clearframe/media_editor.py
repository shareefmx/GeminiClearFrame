from __future__ import annotations

import json
import shutil
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import PIL
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

try:
    import cv2  # type: ignore[import-not-found]
    import numpy as np  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover
    cv2 = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]

from clearframe.config import SUBPROCESS_TIMEOUT_VIDEO
from clearframe.engines import (
    EngineError,
    EngineResult,
    _finalize_output_metadata,
)

LogCallback = Callable[[str, str, int | None], None]

RESOLUTION_SHORT_EDGE: dict[str, int] = {
    "480p": 480,
    "720p": 720,
    "1080p": 1080,
    "2160p": 2160,
}

RESOLUTION_LONG_EDGE: dict[str, int] = {
    "1k": 1024,
    "2k": 2048,
    "4k": 4096,
}

ASPECT_RATIOS: dict[str, tuple[int, int]] = {
    "16:9": (16, 9),
    "9:16": (9, 16),
    "1:1": (1, 1),
    "4:5": (4, 5),
    "4:3": (4, 3),
    "3:2": (3, 2),
}

CLARITY_PRESETS: dict[str, dict[str, Any]] = {
    "off": {
        "clarity": 0.0,
        "sharpness": 1.0,
        "contrast": 1.0,
        "brightness": 1.0,
        "saturation": 1.0,
        "exposure": 0.0,
        "denoise": "off",
        "auto_tone": False,
    },
    "natural": {
        "clarity": 0.45,
        "sharpness": 1.18,
        "contrast": 1.06,
        "brightness": 1.0,
        "saturation": 1.04,
        "exposure": 0.0,
        "denoise": "light",
        "auto_tone": False,
    },
    "crisp": {
        "clarity": 0.85,
        "sharpness": 1.35,
        "contrast": 1.12,
        "brightness": 1.02,
        "saturation": 1.08,
        "exposure": 0.0,
        "denoise": "light",
        "auto_tone": True,
    },
    "ultra": {
        "clarity": 1.25,
        "sharpness": 1.55,
        "contrast": 1.18,
        "brightness": 1.03,
        "saturation": 1.12,
        "exposure": 0.0,
        "denoise": "medium",
        "auto_tone": True,
    },
    "vivid": {
        "clarity": 0.95,
        "sharpness": 1.32,
        "contrast": 1.16,
        "brightness": 1.02,
        "saturation": 1.24,
        "exposure": 0.0,
        "denoise": "light",
        "auto_tone": True,
    },
}

IMAGE_FORMAT_EXTS: dict[str, str] = {
    "jpg": ".jpg",
    "jpeg": ".jpg",
    "png": ".png",
    "webp": ".webp",
    "bmp": ".bmp",
}

VIDEO_FORMAT_EXTS: dict[str, str] = {
    "mp4": ".mp4",
    "mov": ".mov",
    "mkv": ".mkv",
}


@dataclass(frozen=True)
class ResolvedClarity:
    clarity: float
    sharpness: float
    contrast: float
    brightness: float
    saturation: float
    exposure: float
    denoise: str
    auto_tone: bool


def get_media_tools_status() -> dict[str, Any]:
    """Report backend media library availability for health and doctor checks."""
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    return {
        "pillow": {
            "available": True,
            "version": getattr(PIL, "__version__", "unknown"),
        },
        "opencv": {
            "available": cv2 is not None,
            "version": getattr(cv2, "__version__", None) if cv2 is not None else None,
        },
        "numpy": {
            "available": np is not None,
            "version": getattr(np, "__version__", None) if np is not None else None,
        },
        "ffmpeg": {
            "available": ffmpeg_path is not None,
            "path": ffmpeg_path,
        },
        "ffprobe": {
            "available": ffprobe_path is not None,
            "path": ffprobe_path,
        },
    }


def resolve_clarity_settings(options: dict[str, Any] | None) -> ResolvedClarity:
    """Resolve preset or custom clarity parameters cleanly."""
    opts = options or {}
    preset_name = str(opts.get("clarity_preset") or "off").lower()
    if preset_name in CLARITY_PRESETS:
        base = CLARITY_PRESETS[preset_name]
        return ResolvedClarity(
            clarity=float(base["clarity"]),
            sharpness=float(base["sharpness"]),
            contrast=float(base["contrast"]),
            brightness=float(base["brightness"]),
            saturation=float(base["saturation"]),
            exposure=max(-2.0, min(2.0, float(opts.get("exposure", 0.0) or 0.0))),
            denoise=str(base["denoise"]),
            auto_tone=bool(base["auto_tone"]),
        )
    return ResolvedClarity(
        clarity=max(0.0, min(2.0, float(opts.get("clarity", 0.0) or 0.0))),
        sharpness=max(0.5, min(2.5, float(opts.get("sharpness", 1.0) or 1.0))),
        contrast=max(0.5, min(2.0, float(opts.get("contrast", 1.0) or 1.0))),
        brightness=max(0.5, min(2.0, float(opts.get("brightness", 1.0) or 1.0))),
        saturation=max(0.0, min(2.0, float(opts.get("saturation", 1.0) or 1.0))),
        exposure=max(-2.0, min(2.0, float(opts.get("exposure", 0.0) or 0.0))),
        denoise=str(opts.get("denoise") or "off").lower(),
        auto_tone=bool(opts.get("auto_tone", False)),
    )


def has_active_edit_options(options: dict[str, Any] | None) -> bool:
    """Return True if any edit, trim, crop, resolution, clarity, or format option is active."""
    if not options:
        return False
    clarity = resolve_clarity_settings(options)
    if (
        clarity.clarity > 0.0
        or clarity.sharpness != 1.0
        or clarity.contrast != 1.0
        or clarity.brightness != 1.0
        or clarity.saturation != 1.0
        or clarity.exposure != 0.0
        or clarity.denoise != "off"
        or clarity.auto_tone
    ):
        return True
    if str(options.get("resolution") or "original").lower() != "original":
        return True
    if str(options.get("aspect_ratio") or "original").lower() != "original":
        return True
    if options.get("crop_w") is not None and options.get("crop_h") is not None:
        return True
    if int(options.get("rotate") or 0) in {90, 180, 270}:
        return True
    if bool(options.get("flip_h")) or bool(options.get("flip_v")):
        return True
    if options.get("trim_start") is not None or options.get("trim_end") is not None:
        return True
    if float(options.get("speed") or 1.0) != 1.0:
        return True
    if str(options.get("video_codec") or "auto").lower() not in {"auto", ""}:
        return True
    if options.get("preserve_audio") is False:
        return True
    fmt = str(options.get("output_format") or "original").lower()
    return fmt != "original"


def compute_target_size(
    width: int,
    height: int,
    resolution: str,
    ensure_even: bool = False,
) -> tuple[int, int]:
    """Compute output dimensions preserving aspect ratio for 480p-2160p and 1K-4K presets."""
    res_key = str(resolution or "original").lower()
    if res_key in RESOLUTION_LONG_EDGE:
        target_long = RESOLUTION_LONG_EDGE[res_key]
        if width >= height:
            new_w = target_long
            new_h = max(2, round(height * (target_long / width)))
        else:
            new_h = target_long
            new_w = max(2, round(width * (target_long / height)))
    elif res_key in RESOLUTION_SHORT_EDGE:
        target_short = RESOLUTION_SHORT_EDGE[res_key]
        if width >= height:
            new_h = target_short
            new_w = max(2, round(width * (target_short / height)))
        else:
            new_w = target_short
            new_h = max(2, round(height * (target_short / width)))
    else:
        new_w, new_h = width, height

    if ensure_even:
        new_w = max(2, ((new_w + 1) // 2) * 2)
        new_h = max(2, ((new_h + 1) // 2) * 2)
    return new_w, new_h


def resolve_output_ext(media_type: str, current_ext: str, output_format: str | None) -> str:
    """Resolve target file extension from requested format or keep current extension."""
    fmt = str(output_format or "original").lower().strip(".")
    if not fmt or fmt == "original":
        return current_ext.lower()
    mapping = IMAGE_FORMAT_EXTS if media_type == "image" else VIDEO_FORMAT_EXTS
    if fmt not in mapping:
        raise ValueError(f"Unsupported {media_type} output format '{fmt}'.")
    return mapping[fmt]


def _parse_fps(raw_rate: str | None) -> float | None:
    if not raw_rate or "/" not in raw_rate:
        try:
            val = float(raw_rate or 0)
            return round(val, 2) if val > 0 else None
        except ValueError:
            return None
    num_s, den_s = raw_rate.split("/", 1)
    try:
        num = float(num_s)
        den = float(den_s)
        if den <= 0 or num <= 0:
            return None
        return round(num / den, 2)
    except ValueError:
        return None


def probe_media(path: Path, media_type: str) -> dict[str, Any]:
    """Inspect dimensions and stream metadata using Pillow or ffprobe."""
    if not path.is_file():
        return {}
    if media_type == "image":
        try:
            with Image.open(path) as raw:
                oriented = ImageOps.exif_transpose(raw)
                return {
                    "width": oriented.width,
                    "height": oriented.height,
                    "format": (raw.format or path.suffix.lstrip(".")).upper(),
                    "mode": raw.mode,
                }
        except Exception:
            return {}

    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return {}
    proc = subprocess.run(  # noqa: S603
        [
            ffprobe_bin,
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
        timeout=15,
        shell=False,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {}
    try:
        parsed = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {}

    streams = parsed.get("streams") or []
    fmt = parsed.get("format") or {}
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    has_audio = audio_stream is not None
    info: dict[str, Any] = {
        "has_audio": has_audio,
        "format": str(fmt.get("format_name") or path.suffix.lstrip(".")).split(",")[0].upper(),
    }
    if video_stream:
        info["width"] = int(video_stream.get("width") or 0) or None
        info["height"] = int(video_stream.get("height") or 0) or None
        info["codec"] = video_stream.get("codec_name")
        raw_rate = video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate")
        info["fps"] = _parse_fps(raw_rate)
    if audio_stream:
        info["audio_codec"] = audio_stream.get("codec_name")
        info["audio_channels"] = audio_stream.get("channels")
        info["sample_rate"] = audio_stream.get("sample_rate")
    raw_bit_rate = fmt.get("bit_rate")
    try:
        if raw_bit_rate is not None:
            info["bitrate_kbps"] = round(int(raw_bit_rate) / 1000)
    except (TypeError, ValueError):
        pass
    raw_dur = (video_stream or {}).get("duration") or fmt.get("duration")
    try:
        if raw_dur is not None:
            info["duration"] = round(float(raw_dur), 2)
    except (TypeError, ValueError):
        pass
    return info


def _center_crop_image(img: Image.Image, aspect_ratio: str) -> Image.Image:
    if aspect_ratio not in ASPECT_RATIOS:
        return img
    rw, rh = ASPECT_RATIOS[aspect_ratio]
    w, h = img.size
    target_ratio = rw / rh
    current_ratio = w / h
    if abs(current_ratio - target_ratio) < 1e-4:
        return img
    if current_ratio > target_ratio:
        new_w = max(2, int(round(h * target_ratio)))
        left = (w - new_w) // 2
        return img.crop((left, 0, left + new_w, h))
    new_h = max(2, int(round(w / target_ratio)))
    top = (h - new_h) // 2
    return img.crop((0, top, w, top + new_h))


def _custom_crop_image(img: Image.Image, opts: dict[str, Any]) -> Image.Image:
    cx = opts.get("crop_x")
    cy = opts.get("crop_y")
    cw = opts.get("crop_w")
    ch = opts.get("crop_h")
    if cx is None or cy is None or cw is None or ch is None:
        return img
    w, h = img.size
    x0 = max(0, min(w - 2, int(round(float(cx) * w))))
    y0 = max(0, min(h - 2, int(round(float(cy) * h))))
    x1 = max(x0 + 2, min(w, int(round((float(cx) + float(cw)) * w))))
    y1 = max(y0 + 2, min(h, int(round((float(cy) + float(ch)) * h))))
    return img.crop((x0, y0, x1, y1))


def _save_pillow_image(
    img: Image.Image,
    output_path: Path,
    *,
    icc_profile: bytes | None = None,
    quality: int = 94,
) -> None:
    ext = output_path.suffix.lower()
    q = max(50, min(100, int(quality)))
    tmp_path = output_path.with_name(f"stage_{output_path.stem}{output_path.suffix}")
    tmp_path.unlink(missing_ok=True)
    extra: dict[str, Any] = {}
    if icc_profile:
        extra["icc_profile"] = icc_profile

    if ext in {".jpg", ".jpeg"}:
        if img.mode in {"RGBA", "LA"}:
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")
        img.save(tmp_path, format="JPEG", quality=q, subsampling=0, optimize=True, **extra)
    elif ext == ".webp":
        if img.mode not in {"RGB", "RGBA"}:
            img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
        img.save(tmp_path, format="WEBP", quality=q, method=6, **extra)
    elif ext == ".bmp":
        if img.mode != "RGB":
            img = img.convert("RGB")
        img.save(tmp_path, format="BMP")
    else:
        if img.mode == "P":
            img = img.convert("RGBA" if "transparency" in img.info else "RGB")
        img.save(tmp_path, format="PNG", optimize=True, **extra)
    tmp_path.replace(output_path)


def edit_image(
    input_path: Path,
    output_path: Path,
    options: dict[str, Any] | None = None,
    on_log: LogCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> EngineResult:
    """Apply editing, resolution scaling (480p-2160p), and clarity enhancement via Pillow."""
    opts = options or {}
    if cancel_event and cancel_event.is_set():
        return EngineResult(status="cancelled", exit_code=-2, message="Job cancelled by user.")

    clarity_cfg = resolve_clarity_settings(opts)
    resolution = str(opts.get("resolution") or "original").lower()
    aspect_ratio = str(opts.get("aspect_ratio") or "original").lower()
    rotate = int(opts.get("rotate") or 0)
    flip_h = bool(opts.get("flip_h", False))
    flip_v = bool(opts.get("flip_v", False))
    image_quality = int(opts.get("image_quality") or 94)

    if on_log:
        on_log("info", f"Loading image in Pillow ({input_path.name}).", 25)

    with Image.open(input_path) as raw_img:
        icc_profile = raw_img.info.get("icc_profile")
        img = ImageOps.exif_transpose(raw_img)
        has_alpha = "A" in img.getbands() or (img.mode == "P" and "transparency" in img.info)
        if has_alpha:
            rgba = img.convert("RGBA")
            alpha_channel: Image.Image | None = rgba.getchannel("A")
            rgb = rgba.convert("RGB")
        else:
            alpha_channel = None
            rgb = img.convert("RGB")

    # 1. Manual custom crop & aspect ratio crop
    rgb = _custom_crop_image(rgb, opts)
    if alpha_channel is not None:
        alpha_channel = _custom_crop_image(alpha_channel, opts)
    if aspect_ratio in ASPECT_RATIOS:
        rgb = _center_crop_image(rgb, aspect_ratio)
        if alpha_channel is not None:
            alpha_channel = _center_crop_image(alpha_channel, aspect_ratio)
        if on_log:
            on_log("info", f"Cropped image to {aspect_ratio} ({rgb.width}x{rgb.height}).", 40)

    if cancel_event and cancel_event.is_set():
        return EngineResult(status="cancelled", exit_code=-2, message="Job cancelled by user.")

    # 2. Flip and rotate
    if flip_h:
        rgb = ImageOps.mirror(rgb)
        if alpha_channel is not None:
            alpha_channel = ImageOps.mirror(alpha_channel)
    if flip_v:
        rgb = ImageOps.flip(rgb)
        if alpha_channel is not None:
            alpha_channel = ImageOps.flip(alpha_channel)
    if rotate in {90, 180, 270}:
        rgb = rgb.rotate(-rotate, expand=True)
        if alpha_channel is not None:
            alpha_channel = alpha_channel.rotate(-rotate, expand=True)

    # 3. Edge-preserving pixel denoise before upscaling to prevent noise amplification
    if clarity_cfg.denoise in {"light", "medium"}:
        if cv2 is not None and np is not None:
            arr = np.array(rgb)
            d_val = 5 if clarity_cfg.denoise == "light" else 7
            sigma_c = 28 if clarity_cfg.denoise == "light" else 52
            denoised_arr = cv2.bilateralFilter(arr, d=d_val, sigmaColor=sigma_c, sigmaSpace=sigma_c)
            blend = 0.55 if clarity_cfg.denoise == "light" else 0.85
            merged = np.clip(
                arr.astype(np.float32) * (1.0 - blend) + denoised_arr.astype(np.float32) * blend,
                0,
                255,
            ).astype(np.uint8)
            rgb = Image.fromarray(merged, mode="RGB")
            if on_log:
                on_log(
                    "info",
                    f"Applied OpenCV edge-preserving {clarity_cfg.denoise} noise reduction.",
                    55,
                )
        else:
            filtered = rgb.filter(ImageFilter.MedianFilter(size=3))
            blend_alpha = 0.35 if clarity_cfg.denoise == "light" else 0.7
            rgb = Image.blend(rgb, filtered, blend_alpha)
            if on_log:
                on_log("info", f"Applied {clarity_cfg.denoise} noise reduction.", 55)

    # 4. Resolution scaling (480p-2160p / 1K-4K)
    target_w, target_h = compute_target_size(rgb.width, rgb.height, resolution, ensure_even=False)
    if (target_w, target_h) != (rgb.width, rgb.height):
        rgb = rgb.resize((target_w, target_h), Image.Resampling.LANCZOS)
        if alpha_channel is not None:
            alpha_channel = alpha_channel.resize((target_w, target_h), Image.Resampling.LANCZOS)
        if on_log:
            on_log(
                "info",
                f"Resized image to {resolution} ({target_w}x{target_h}) using Lanczos.",
                70,
            )

    if cancel_event and cancel_event.is_set():
        return EngineResult(status="cancelled", exit_code=-2, message="Job cancelled by user.")

    # 5. Pixel-level clarity (LAB CLAHE + detail enhance + unsharp) & tonal tuning
    if (clarity_cfg.auto_tone or clarity_cfg.clarity > 0.0) and cv2 is not None and np is not None:
        arr = np.array(rgb)
        lab = cv2.cvtColor(arr, cv2.COLOR_RGB2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clip_lim = 1.2 + (clarity_cfg.clarity * 0.9 if clarity_cfg.clarity > 0.0 else 0.4)
        clahe = cv2.createCLAHE(clipLimit=min(3.0, clip_lim), tileGridSize=(8, 8))
        l_clahe = clahe.apply(l_ch)
        clahe_blend = min(0.55, 0.20 + clarity_cfg.clarity * 0.25)
        l_out = cv2.addWeighted(l_ch, 1.0 - clahe_blend, l_clahe, clahe_blend, 0.0)
        rgb_clahe = cv2.cvtColor(cv2.merge((l_out, a_ch, b_ch)), cv2.COLOR_LAB2RGB)
        if clarity_cfg.clarity >= 0.4:
            # detailEnhance expects BGR channel order for accurate luminance weighting.
            # On >2K images, compute residual detail at capped resolution to keep 4K RAM/CPU low.
            bgr_clahe = cv2.cvtColor(rgb_clahe, cv2.COLOR_RGB2BGR)
            h_img, w_img = bgr_clahe.shape[:2]
            sigma_r = min(0.35, 0.10 + clarity_cfg.clarity * 0.12)
            detail_mix = min(0.45, clarity_cfg.clarity * 0.28)
            if max(h_img, w_img) > 2048:
                scale = 2048.0 / max(h_img, w_img)
                sw, sh = max(2, int(round(w_img * scale))), max(2, int(round(h_img * scale)))
                bgr_small = cv2.resize(bgr_clahe, (sw, sh), interpolation=cv2.INTER_AREA)
                det_small = cv2.detailEnhance(bgr_small, sigma_s=8, sigma_r=sigma_r)
                delta_small = det_small.astype(np.int16) - bgr_small.astype(np.int16)
                delta_full = cv2.resize(
                    delta_small.astype(np.float32),
                    (w_img, h_img),
                    interpolation=cv2.INTER_LINEAR,
                )
                rgb_delta = cv2.cvtColor(delta_full, cv2.COLOR_BGR2RGB)
                rgb_clahe = np.clip(
                    rgb_clahe.astype(np.float32) + rgb_delta * detail_mix,
                    0,
                    255,
                ).astype(np.uint8)
            else:
                detail_bgr = cv2.detailEnhance(bgr_clahe, sigma_s=8, sigma_r=sigma_r)
                detail_img = cv2.cvtColor(detail_bgr, cv2.COLOR_BGR2RGB)
                rgb_clahe = cv2.addWeighted(
                    rgb_clahe, 1.0 - detail_mix, detail_img, detail_mix, 0.0
                )
        rgb = Image.fromarray(rgb_clahe, mode="RGB")
    elif clarity_cfg.auto_tone:
        toned = ImageOps.autocontrast(rgb, cutoff=0.5)
        rgb = Image.blend(rgb, toned, 0.4)

    if clarity_cfg.exposure != 0.0:
        gain = 2.0**clarity_cfg.exposure
        if np is not None:
            exp_arr = np.clip(np.array(rgb, dtype=np.float32) * gain, 0.0, 255.0).astype(np.uint8)
            rgb = Image.fromarray(exp_arr, mode="RGB")
        else:
            rgb = ImageEnhance.Brightness(rgb).enhance(gain)

    if clarity_cfg.clarity > 0.0:
        detail_pct = max(1, int(round(clarity_cfg.clarity * 95)))
        micro_pct = max(1, int(round(clarity_cfg.clarity * 22)))
        rgb = rgb.filter(ImageFilter.UnsharpMask(radius=2.0, percent=detail_pct, threshold=2))
        rgb = rgb.filter(ImageFilter.UnsharpMask(radius=9.0, percent=micro_pct, threshold=0))
    if clarity_cfg.sharpness != 1.0:
        rgb = ImageEnhance.Sharpness(rgb).enhance(clarity_cfg.sharpness)
    if clarity_cfg.contrast != 1.0:
        rgb = ImageEnhance.Contrast(rgb).enhance(clarity_cfg.contrast)
    if clarity_cfg.brightness != 1.0:
        rgb = ImageEnhance.Brightness(rgb).enhance(clarity_cfg.brightness)
    if clarity_cfg.saturation != 1.0:
        rgb = ImageEnhance.Color(rgb).enhance(clarity_cfg.saturation)

    if on_log and (
        clarity_cfg.clarity > 0.0
        or clarity_cfg.sharpness != 1.0
        or clarity_cfg.auto_tone
        or clarity_cfg.exposure != 0.0
    ):
        engine_note = "OpenCV LAB CLAHE + Pillow" if cv2 is not None else "Pillow"
        on_log("info", f"Applied pixel clarity & detail enhancement ({engine_note}).", 85)

    final_img: Image.Image = rgb
    if alpha_channel is not None and output_path.suffix.lower() in {".png", ".webp"}:
        final_img = rgb.copy()
        final_img.putalpha(alpha_channel)

    _save_pillow_image(
        final_img,
        output_path,
        icc_profile=icc_profile,
        quality=image_quality,
    )
    preserved = _finalize_output_metadata(input_path, output_path, "image", opts, on_log)

    if on_log:
        on_log(
            "info",
            f"Saved edited image ({final_img.width}x{final_img.height}) as {output_path.suffix}.",
            96,
        )
    return EngineResult(
        status="completed",
        exit_code=0,
        message=f"Image enhanced & exported ({final_img.width}x{final_img.height}).",
        metadata_preserved=preserved,
    )


@lru_cache(maxsize=4)
def _ffmpeg_supports_cas(ffmpeg_bin: str) -> bool:
    try:
        proc = subprocess.run(  # noqa: S603
            [ffmpeg_bin, "-h", "filter=cas"],
            capture_output=True,
            text=True,
            timeout=5,
            shell=False,
            check=False,
        )
        return proc.returncode == 0 and "Contrast Adaptive Sharpen" in (proc.stdout + proc.stderr)
    except (OSError, subprocess.SubprocessError):
        return False


_AUDIO_COPY_SAFE = {"aac", "mp3", "alac", "ac3", "eac3", "pcm_s16le", "pcm_s24le"}


def build_ffmpeg_edit_command(
    ffmpeg_bin: str,
    input_path: Path,
    output_path: Path,
    options: dict[str, Any] | None = None,
    has_audio: bool = True,
    audio_codec: str | None = None,
) -> list[str]:
    """Build a safe, validated FFmpeg command for video editing, codec choice & enhancement."""
    opts = options or {}
    clarity_cfg = resolve_clarity_settings(opts)
    resolution = str(opts.get("resolution") or "original").lower()
    aspect_ratio = str(opts.get("aspect_ratio") or "original").lower()
    rotate = int(opts.get("rotate") or 0)
    flip_h = bool(opts.get("flip_h", False))
    flip_v = bool(opts.get("flip_v", False))
    speed = max(0.5, min(2.0, float(opts.get("speed") or 1.0)))
    preserve_audio = opts.get("preserve_audio", True) is not False
    video_codec = str(opts.get("video_codec") or "auto").lower()
    crf = max(12, min(35, int(opts.get("video_crf") or 18)))
    preset = str(opts.get("video_preset") or "medium").lower()
    if preset not in {"ultrafast", "veryfast", "fast", "medium", "slow"}:
        preset = "medium"

    trim_start = opts.get("trim_start")
    trim_end = opts.get("trim_end")
    start_sec = float(trim_start) if trim_start is not None and trim_start != "" else None
    end_sec = float(trim_end) if trim_end is not None and trim_end != "" else None
    if start_sec is not None and start_sec < 0:
        raise ValueError("trim_start must be >= 0.")
    if end_sec is not None:
        if end_sec <= 0:
            raise ValueError("trim_end must be > 0.")
        if start_sec is not None and end_sec <= start_sec:
            raise ValueError("trim_end must be greater than trim_start.")

    cmd: list[str] = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]
    if start_sec is not None and start_sec > 0:
        cmd.extend(["-ss", f"{start_sec:.3f}"])
    cmd.extend(["-i", str(input_path)])
    if end_sec is not None:
        duration_sec = end_sec - (start_sec or 0.0)
        cmd.extend(["-t", f"{duration_sec:.3f}"])

    vfilters: list[str] = []

    cx, cy, cw, ch = opts.get("crop_x"), opts.get("crop_y"), opts.get("crop_w"), opts.get("crop_h")
    if cx is not None and cy is not None and cw is not None and ch is not None:
        vfilters.append(
            f"crop='trunc(iw*{float(cw):.4f}/2)*2':'trunc(ih*{float(ch):.4f}/2)*2':"
            f"'trunc(iw*{float(cx):.4f}/2)*2':'trunc(ih*{float(cy):.4f}/2)*2'"
        )

    if aspect_ratio in ASPECT_RATIOS:
        rw, rh = ASPECT_RATIOS[aspect_ratio]
        vfilters.append(f"crop='trunc(min(iw,ih*{rw}/{rh})/2)*2':'trunc(min(ih,iw*{rw}/{rw})/2)*2'")

    if flip_h:
        vfilters.append("hflip")
    if flip_v:
        vfilters.append("vflip")
    if rotate == 90:
        vfilters.append("transpose=1")
    elif rotate == 180:
        vfilters.append("transpose=1,transpose=1")
    elif rotate == 270:
        vfilters.append("transpose=2")

    if clarity_cfg.denoise == "light":
        vfilters.append("hqdn3d=1.5:1.5:4:4")
    elif clarity_cfg.denoise == "medium":
        vfilters.append("hqdn3d=3.0:2.5:6:6")

    if resolution in RESOLUTION_LONG_EDGE:
        target = RESOLUTION_LONG_EDGE[resolution]
        vfilters.append(
            f"scale='if(gte(iw,ih),{target},trunc((iw*{target}/ih+1)/2)*2)':"
            f"'if(gte(iw,ih),trunc((ih*{target}/iw+1)/2)*2,{target})':flags=lanczos"
        )
    elif resolution in RESOLUTION_SHORT_EDGE:
        target = RESOLUTION_SHORT_EDGE[resolution]
        vfilters.append(
            f"scale='if(gte(iw,ih),trunc((iw*{target}/ih+1)/2)*2,{target})':"
            f"'if(gte(iw,ih),{target},trunc((ih*{target}/iw+1)/2)*2)':flags=lanczos"
        )
    else:
        # Ensure even dimensions required by H.264/HEVC yuv420p
        vfilters.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")

    if (
        clarity_cfg.contrast != 1.0
        or clarity_cfg.brightness != 1.0
        or clarity_cfg.saturation != 1.0
        or clarity_cfg.exposure != 0.0
        or clarity_cfg.auto_tone
    ):
        eq_b = max(
            -0.75,
            min(0.75, (clarity_cfg.brightness - 1.0) * 0.35 + clarity_cfg.exposure * 0.25),
        )
        eq_c = max(0.0, min(3.0, clarity_cfg.contrast))
        eq_s = max(0.0, min(3.0, clarity_cfg.saturation))
        eq_g = 0.96 if clarity_cfg.auto_tone else 1.0
        vfilters.append(
            f"eq=brightness={eq_b:.3f}:contrast={eq_c:.3f}:saturation={eq_s:.3f}:gamma={eq_g:.2f}"
        )

    if clarity_cfg.clarity > 0.0 or clarity_cfg.sharpness != 1.0:
        if clarity_cfg.clarity > 0.0 and _ffmpeg_supports_cas(ffmpeg_bin):
            cas_strength = max(0.1, min(0.85, clarity_cfg.clarity * 0.45))
            vfilters.append(f"cas=strength={cas_strength:.2f}")
        luma_amt = max(-1.5, min(2.5, clarity_cfg.clarity * 0.65 + (clarity_cfg.sharpness - 1.0)))
        if abs(luma_amt) >= 0.05:
            vfilters.append(f"unsharp=5:5:{luma_amt:.2f}:5:5:0.0")

    if speed != 1.0:
        vfilters.append(f"setpts={1.0 / speed:.4f}*PTS")

    can_stream_copy = (
        video_codec == "copy"
        and speed == 1.0
        and resolution == "original"
        and aspect_ratio == "original"
        and cx is None
        and rotate == 0
        and not flip_h
        and not flip_v
        and clarity_cfg.clarity == 0.0
        and clarity_cfg.sharpness == 1.0
        and clarity_cfg.contrast == 1.0
        and clarity_cfg.brightness == 1.0
        and clarity_cfg.saturation == 1.0
        and clarity_cfg.exposure == 0.0
        and clarity_cfg.denoise == "off"
        and not clarity_cfg.auto_tone
    )

    if can_stream_copy:
        cmd.extend(["-c:v", "copy"])
    elif video_codec == "hevc":
        cmd.extend(["-c:v", "libx265", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p"])
    elif video_codec == "vp9":
        cmd.extend(["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", str(min(45, crf + 10))])
    else:
        cmd.extend(["-vf", ",".join(vfilters)])
        cmd.extend(["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p"])

    if not can_stream_copy and video_codec in {"hevc", "vp9"}:
        # Insert -vf right before -c:v
        cv_idx = cmd.index("-c:v")
        cmd[cv_idx:cv_idx] = ["-vf", ",".join(vfilters)]

    if not preserve_audio:
        cmd.append("-an")
    elif has_audio:
        out_ext = output_path.suffix.lower()
        codec_low = (audio_codec or "").lower()
        can_copy_audio = speed == 1.0 and (
            out_ext == ".mkv" or (codec_low in _AUDIO_COPY_SAFE and video_codec != "vp9")
        )
        if can_copy_audio:
            cmd.extend(["-c:a", "copy"])
        elif speed != 1.0:
            a_enc = "libopus" if video_codec == "vp9" else "aac"
            cmd.extend(["-af", f"atempo={speed:.4f}", "-c:a", a_enc, "-b:a", "192k"])
        else:
            a_enc = "libopus" if video_codec == "vp9" else "aac"
            cmd.extend(["-c:a", a_enc, "-b:a", "192k"])

    if output_path.suffix.lower() in {".mp4", ".mov"}:
        cmd.extend(["-movflags", "+faststart"])

    cmd.extend(["-progress", "pipe:1", "-nostats", str(output_path)])
    return cmd


def edit_video(
    input_path: Path,
    output_path: Path,
    options: dict[str, Any] | None = None,
    on_log: LogCallback | None = None,
    cancel_event: threading.Event | None = None,
    on_process: Callable[[subprocess.Popen[str] | None], None] | None = None,
) -> EngineResult:
    """Apply video editing, clarity enhancement, and 480p-2160p scaling via FFmpeg."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise EngineError(
            "FFmpeg is required for video editing and resolution enhancement. "
            "Install FFmpeg and ensure it is on PATH."
        )

    if cancel_event and cancel_event.is_set():
        return EngineResult(status="cancelled", exit_code=-2, message="Job cancelled by user.")

    opts = options or {}
    info = probe_media(input_path, "video")
    speed = max(0.5, min(2.0, float(opts.get("speed") or 1.0)))
    # Avoid adding -af atempo when ffprobe is unavailable/silent; -af without an audio stream fails.
    has_audio = bool(info.get("has_audio", speed == 1.0))
    audio_codec = str(info.get("audio_codec") or "") or None
    total_dur = float(info.get("duration") or 0.0)

    start_sec = float(opts["trim_start"]) if opts.get("trim_start") not in (None, "") else 0.0
    if total_dur > 0 and start_sec >= total_dur:
        return EngineResult(
            status="failed",
            exit_code=1,
            message=f"Trim start ({start_sec:.2f}s) exceeds video duration ({total_dur:.2f}s).",
        )
    end_sec = float(opts["trim_end"]) if opts.get("trim_end") not in (None, "") else total_dur
    effective_dur = max(0.1, (end_sec - start_sec) / speed) if total_dur > 0 else 0.0

    stage_out = output_path.with_name(f"stage_{output_path.stem}{output_path.suffix}")
    stage_out.unlink(missing_ok=True)

    cmd = build_ffmpeg_edit_command(
        ffmpeg_bin=ffmpeg_bin,
        input_path=input_path,
        output_path=stage_out,
        options=opts,
        has_audio=has_audio,
        audio_codec=audio_codec,
    )

    if on_log:
        res_label = str(opts.get("resolution") or "original")
        on_log("info", f"Running FFmpeg editor (target resolution: {res_label}).", 20)

    proc = subprocess.Popen(  # noqa: S603
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        shell=False,
        cwd=str(output_path.parent),
    )
    if on_process:
        on_process(proc)

    last_pct = 20
    try:
        if proc.stdout is not None:
            for raw_line in proc.stdout:
                if cancel_event and cancel_event.is_set():
                    proc.terminate()
                    break
                line = raw_line.strip()
                if line.startswith("out_time_us=") and effective_dur > 0 and on_log:
                    try:
                        out_us = int(line.split("=", 1)[1])
                        pct = min(
                            94, max(20, int(20 + (out_us / 1_000_000.0 / effective_dur) * 74))
                        )
                        if pct >= last_pct + 5:
                            last_pct = pct
                            on_log("info", f"Encoding video... {pct}%", pct)
                    except ValueError:
                        pass
        stderr_out = proc.stderr.read() if proc.stderr is not None else ""
        exit_code = proc.wait(timeout=SUBPROCESS_TIMEOUT_VIDEO)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        stage_out.unlink(missing_ok=True)
        return EngineResult(
            status="failed",
            exit_code=-1,
            message=f"Video editor timed out after {SUBPROCESS_TIMEOUT_VIDEO} seconds.",
        )
    finally:
        if on_process:
            on_process(None)

    if cancel_event and cancel_event.is_set():
        stage_out.unlink(missing_ok=True)
        return EngineResult(status="cancelled", exit_code=-2, message="Job cancelled by user.")

    if exit_code == 0 and stage_out.is_file() and stage_out.stat().st_size > 0:
        stage_out.replace(output_path)
        preserved = _finalize_output_metadata(input_path, output_path, "video", opts, on_log)

        out_info = probe_media(output_path, "video")
        dims = (
            f"{out_info['width']}x{out_info['height']}"
            if out_info.get("width") and out_info.get("height")
            else "done"
        )
        if on_log:
            on_log("info", f"Video export complete ({dims}).", 96)
        return EngineResult(
            status="completed",
            exit_code=0,
            message=f"Video edited & enhanced ({dims}).",
            metadata_preserved=preserved,
        )

    stage_out.unlink(missing_ok=True)
    lines = stderr_out.strip().splitlines()
    err_msg = lines[-1] if lines else f"FFmpeg exited {exit_code}"
    return EngineResult(status="failed", exit_code=exit_code, message=err_msg)


def run_media_edit(
    media_type: str,
    input_path: Path,
    output_path: Path,
    options: dict[str, Any] | None = None,
    on_log: LogCallback | None = None,
    cancel_event: threading.Event | None = None,
    on_process: Callable[[subprocess.Popen[Any] | None], None] | None = None,
) -> EngineResult:
    """Dispatch editing & enhancement to the image (Pillow) or video (FFmpeg) backend."""
    if media_type == "image":
        return edit_image(
            input_path, output_path, options, on_log=on_log, cancel_event=cancel_event
        )
    return edit_video(
        input_path,
        output_path,
        options,
        on_log=on_log,
        cancel_event=cancel_event,
        on_process=on_process,
    )
