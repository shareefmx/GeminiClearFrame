import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np

from app.core.config import Settings
from app.services.watermark_detector import (
    build_gemini_star_template,
    build_veo_wordmark_template,
    detect_visible_watermark,
)


def _make_textured_scene(width: int = 640, height: int = 480) -> np.ndarray:
    rng = np.random.default_rng(12345)
    base = np.zeros((height, width, 3), dtype=np.uint8)
    # Smooth gradient + gentle texture
    xs = np.linspace(30, 110, width, dtype=np.uint8)
    ys = np.linspace(40, 100, height, dtype=np.uint8)
    base[:, :, 0] = ys[:, None]
    base[:, :, 1] = xs[None, :]
    base[:, :, 2] = 75
    noise = rng.integers(-6, 7, size=(height, width, 3), dtype=np.int16)
    return np.clip(base.astype(np.int16) + noise, 0, 255).astype(np.uint8)


def _blend_template_bottom_right(
    img: np.ndarray, tmpl: np.ndarray, alpha: float = 0.75, margin: int = 18
) -> np.ndarray:
    out = img.copy()
    th, tw = tmpl.shape[:2]
    y0 = img.shape[0] - th - margin
    x0 = img.shape[1] - tw - margin
    mask = (tmpl / 255.0) * alpha
    for ch in range(3):
        roi = out[y0 : y0 + th, x0 : x0 + tw, ch].astype(np.float32)
        blended = roi * (1.0 - mask) + 255.0 * mask
        out[y0 : y0 + th, x0 : x0 + tw, ch] = np.clip(blended, 0, 255).astype(np.uint8)
    return out


def test_detects_visible_gemini_watermark_on_png_and_compressed_jpeg(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    scene = _make_textured_scene(640, 480)
    star = cv2.resize(build_gemini_star_template(48), (36, 36), interpolation=cv2.INTER_AREA)
    marked = _blend_template_bottom_right(scene, star, alpha=0.8)

    png_path = tmp_path / "gemini.png"
    cv2.imwrite(str(png_path), marked)
    res_png = detect_visible_watermark(png_path, "image/png", settings)
    assert res_png.detected is True
    assert res_png.kind == "gemini_watermark"
    assert res_png.box is not None
    assert res_png.box.x > 640 * 0.68
    assert res_png.box.y > 480 * 0.68
    assert res_png.evidence is not None
    assert res_png.evidence.strength == "unsigned"

    jpg_path = tmp_path / "gemini_compressed.jpg"
    cv2.imwrite(str(jpg_path), marked, [cv2.IMWRITE_JPEG_QUALITY, 75])
    res_jpg = detect_visible_watermark(jpg_path, "image/jpeg", settings)
    assert res_jpg.detected is True
    assert res_jpg.kind == "gemini_watermark"


def test_detects_visible_veo_watermark_on_image_and_mp4_frames(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    scene = _make_textured_scene(640, 480)
    veo = build_veo_wordmark_template()
    marked = _blend_template_bottom_right(scene, veo, alpha=0.85)

    img_path = tmp_path / "veo.png"
    cv2.imwrite(str(img_path), marked)
    res_img = detect_visible_watermark(img_path, "image/png", settings)
    assert res_img.detected is True
    assert res_img.kind == "veo_watermark"

    # Build a 1-second MP4 from the marked frame and test sampled frame detection
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg is not None
    mp4_path = tmp_path / "veo_clip.mp4"
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-loop",
            "1",
            "-i",
            str(img_path),
            "-t",
            "1",
            "-pix_fmt",
            "yuv420p",
            str(mp4_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    res_vid = detect_visible_watermark(mp4_path, "video/mp4", settings)
    assert res_vid.detected is True
    assert res_vid.kind == "veo_watermark"
    assert res_vid.frames_sampled >= 1


def test_unmarked_and_lookalike_images_do_not_false_positive(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)

    # 1. Plain unmarked scene
    unmarked_path = tmp_path / "unmarked.png"
    cv2.imwrite(str(unmarked_path), _make_textured_scene(640, 480))
    assert detect_visible_watermark(unmarked_path, "image/png", settings).detected is False

    # 2. Look-alike solid circle in bottom-right
    circle_img = _make_textured_scene(640, 480)
    cv2.circle(circle_img, (600, 440), 18, (255, 255, 255), -1)
    circle_path = tmp_path / "lookalike_circle.png"
    cv2.imwrite(str(circle_path), circle_img)
    assert detect_visible_watermark(circle_path, "image/png", settings).detected is False

    # 3. Look-alike text "Neo" / "Pro" in bottom-right
    text_img = _make_textured_scene(640, 480)
    cv2.putText(text_img, "Pro", (555, 455), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
    text_path = tmp_path / "lookalike_text.png"
    cv2.imwrite(str(text_path), text_img)
    assert detect_visible_watermark(text_path, "image/png", settings).detected is False
