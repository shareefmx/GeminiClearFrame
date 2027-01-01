from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PORT = 8787
MAX_IMAGE_BYTES = 100 * 1024 * 1024  # 100 MB
MAX_VIDEO_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB
IMAGE_WORKERS = 2
SUBPROCESS_TIMEOUT_IMAGE = 120
SUBPROCESS_TIMEOUT_VIDEO = 3600

ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
ALLOWED_VIDEO_EXTS = {".mp4", ".mov", ".mkv"}

DEFAULT_EDIT_OPTIONS: dict[str, object] = {
    "resolution": "original",
    "clarity_preset": "off",
    "clarity": 0.0,
    "sharpness": 1.0,
    "contrast": 1.0,
    "brightness": 1.0,
    "saturation": 1.0,
    "exposure": 0.0,
    "denoise": "off",
    "auto_tone": False,
    "aspect_ratio": "original",
    "crop_x": None,
    "crop_y": None,
    "crop_w": None,
    "crop_h": None,
    "rotate": 0,
    "flip_h": False,
    "flip_v": False,
    "trim_start": None,
    "trim_end": None,
    "speed": 1.0,
    "output_format": "original",
    "video_codec": "auto",
    "preserve_audio": True,
    "image_quality": 94,
    "video_crf": 18,
    "video_preset": "medium",
}

DEFAULT_APP_SETTINGS: dict[str, object] = {
    "theme": "dark",
    "default_resolution": "original",
    "default_output_format": "original",
    "output_folder": "",
    "image_quality": 94,
    "video_crf": 18,
    "ffmpeg_preset": "medium",
    "image_concurrency": IMAGE_WORKERS,
    "preserve_c2pa": True,
    "strip_gps_by_default": False,
    "auto_clean_temp": True,
}

DEFAULT_SETTINGS: dict[str, object] = {
    "image": {
        "denoise": "off",
        "sigma": 50,
        "strength": 120,
        "threshold": 0.25,
        "force": False,
        "legacy": False,
        "no_legacy": False,
        "force_small": False,
        "force_large": False,
        "region": "",
        "fallback_region": "",
        "snap": False,
        "snap_threshold": None,
        "radius": None,
        "restoration_method": "auto",
    },
    "video": {
        "mark": "auto",
        "legacy": False,
        "no_legacy": False,
        "ml": False,
        "cpu": False,
        "denoise": None,
        "sigma": 50,
        "strength": None,
        "threshold": None,
        "variant": "auto",
        "region": "",
        "fallback_region": "",
        "snap": False,
        "snap_threshold": None,
        "force": False,
        "auto_fallback": True,
        "veo_alpha": None,
        "radius": None,
    },
    "edit": dict(DEFAULT_EDIT_OPTIONS),
    "app": dict(DEFAULT_APP_SETTINGS),
}


def get_data_dir() -> Path:
    """Return the OS-native user data folder, never the current working directory."""
    override = os.environ.get("GEMINICLEARFRAME_DATA_DIR") or os.environ.get("CLEARFRAME_DATA_DIR")
    if override:
        base = Path(override).expanduser().resolve()
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "GeminiClearFrame"
    elif os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        base = Path(local_app) / "GeminiClearFrame"
    else:
        xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        base = Path(xdg) / "GeminiClearFrame"

    base.mkdir(parents=True, exist_ok=True)
    return base


@dataclass(frozen=True)
class AppPaths:
    data_dir: Path
    engines_dir: Path
    jobs_dir: Path
    staged_dir: Path
    exports_dir: Path
    db_path: Path
    settings_path: Path
    pid_path: Path

    def __init__(
        self,
        data_dir: Path,
        engines_dir: Path,
        jobs_dir: Path,
        db_path: Path,
        settings_path: Path,
        pid_path: Path,
        staged_dir: Path | None = None,
        exports_dir: Path | None = None,
    ) -> None:
        resolved_staged = staged_dir or (data_dir / "staged")
        resolved_exports = exports_dir or (data_dir / "exports")
        resolved_staged.mkdir(parents=True, exist_ok=True)
        resolved_exports.mkdir(parents=True, exist_ok=True)
        object.__setattr__(self, "data_dir", data_dir)
        object.__setattr__(self, "engines_dir", engines_dir)
        object.__setattr__(self, "jobs_dir", jobs_dir)
        object.__setattr__(self, "staged_dir", resolved_staged)
        object.__setattr__(self, "exports_dir", resolved_exports)
        object.__setattr__(self, "db_path", db_path)
        object.__setattr__(self, "settings_path", settings_path)
        object.__setattr__(self, "pid_path", pid_path)

    @classmethod
    def resolve(cls) -> AppPaths:
        root = get_data_dir()
        engines = root / "engines"
        jobs = root / "jobs"
        staged = root / "staged"
        exports = root / "exports"
        for d in (engines, jobs, staged, exports):
            d.mkdir(parents=True, exist_ok=True)
        return cls(
            data_dir=root,
            engines_dir=engines,
            jobs_dir=jobs,
            staged_dir=staged,
            exports_dir=exports,
            db_path=root / "geminiclearframe.db",
            settings_path=root / "settings.json",
            pid_path=root / "server.json",
        )


def load_settings(paths: AppPaths | None = None) -> dict[str, object]:
    resolved = paths or AppPaths.resolve()
    merged = json.loads(json.dumps(DEFAULT_SETTINGS))
    if resolved.settings_path.exists():
        try:
            saved = json.loads(resolved.settings_path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                for section in ("image", "video", "edit", "app"):
                    if isinstance(saved.get(section), dict):
                        merged[section].update(saved[section])
        except (OSError, json.JSONDecodeError):
            pass
    return merged


def save_settings(payload: dict[str, object], paths: AppPaths | None = None) -> dict[str, object]:
    resolved = paths or AppPaths.resolve()
    current = load_settings(resolved)
    for section in ("image", "video", "edit", "app"):
        if isinstance(payload.get(section), dict):
            current[section].update(payload[section])
    tmp_path = resolved.settings_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(current, indent=2), encoding="utf-8")
    tmp_path.replace(resolved.settings_path)
    return current
