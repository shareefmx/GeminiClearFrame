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
    "denoise": "off",
    "auto_tone": False,
    "aspect_ratio": "original",
    "rotate": 0,
    "flip_h": False,
    "flip_v": False,
    "trim_start": None,
    "trim_end": None,
    "speed": 1.0,
    "output_format": "original",
}

DEFAULT_SETTINGS: dict[str, object] = {
    "image": {
        "denoise": "off",
        "sigma": 50,
        "strength": 120,
        "threshold": 0.25,
        "force": False,
        "legacy": False,
    },
    "video": {
        "mark": "auto",
        "legacy": False,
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
    },
    "edit": dict(DEFAULT_EDIT_OPTIONS),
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
    db_path: Path
    settings_path: Path
    pid_path: Path

    @classmethod
    def resolve(cls) -> AppPaths:
        root = get_data_dir()
        engines = root / "engines"
        jobs = root / "jobs"
        engines.mkdir(parents=True, exist_ok=True)
        jobs.mkdir(parents=True, exist_ok=True)
        return cls(
            data_dir=root,
            engines_dir=engines,
            jobs_dir=jobs,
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
                for section in ("image", "video", "edit"):
                    if isinstance(saved.get(section), dict):
                        merged[section].update(saved[section])
        except (OSError, json.JSONDecodeError):
            pass
    return merged


def save_settings(payload: dict[str, object], paths: AppPaths | None = None) -> dict[str, object]:
    resolved = paths or AppPaths.resolve()
    current = load_settings(resolved)
    for section in ("image", "video", "edit"):
        if isinstance(payload.get(section), dict):
            current[section].update(payload[section])
    resolved.settings_path.write_text(json.dumps(current, indent=2), encoding="utf-8")
    return current
