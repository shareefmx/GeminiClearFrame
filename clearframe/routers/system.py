from __future__ import annotations

import json
import platform
import shutil
import sqlite3
import sys
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import ValidationError

from clearframe import __app_name__, __author__, __homepage__, __version__
from clearframe.config import load_settings, save_settings
from clearframe.engines import EngineError, detect_platform, get_engines_status
from clearframe.media_editor import CLARITY_PRESETS, get_media_tools_status
from clearframe.routers.common import get_manager, get_paths
from clearframe.schemas import AppSettingsSchema, EditOptions, ImageJobOptions, VideoJobOptions

router = APIRouter(prefix="/api", tags=["system"])


def _get_disk_info(path_str: str) -> dict[str, int]:
    try:
        usage = shutil.disk_usage(path_str)
        return {
            "total_bytes": usage.total,
            "used_bytes": usage.used,
            "free_bytes": usage.free,
        }
    except OSError:
        return {"total_bytes": 0, "used_bytes": 0, "free_bytes": 0}


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    p = get_paths(request)
    m = get_manager(request)
    engines = get_engines_status(p)
    jobs_summary = m.list_jobs(page=1, page_size=1)
    dashboard_stats = m.get_dashboard_stats()
    return {
        "status": "ok",
        "app": __app_name__,
        "version": __version__,
        "author": __author__,
        "homepage": __homepage__,
        "data_dir": str(p.data_dir),
        "engines": engines,
        "media_tools": get_media_tools_status(),
        "stats": jobs_summary["stats"],
        "dashboard_stats": dashboard_stats,
        "csrf_token": getattr(request.app.state, "csrf_token", ""),
    }


@router.get("/system/info")
def system_info(request: Request) -> dict[str, Any]:
    p = get_paths(request)
    m = get_manager(request)
    os_key, arch_key = detect_platform()
    tools = get_media_tools_status()
    exiftool_path = shutil.which("exiftool")
    dashboard_stats = m.get_dashboard_stats()

    return {
        "app": __app_name__,
        "version": __version__,
        "author": __author__,
        "homepage": __homepage__,
        "python_version": sys.version.split()[0],
        "platform": f"{os_key}/{arch_key}",
        "os_release": platform.platform(),
        "sqlite_version": sqlite3.sqlite_version,
        "data_dir": str(p.data_dir),
        "jobs_dir": str(p.jobs_dir),
        "staged_dir": str(p.staged_dir),
        "disk": _get_disk_info(str(p.data_dir)),
        "app_storage_bytes": dashboard_stats["storage_bytes"],
        "engines": get_engines_status(p),
        "tools": {
            **tools,
            "exiftool": {"available": exiftool_path is not None, "path": exiftool_path},
            "sqlite": {"available": True, "version": sqlite3.sqlite_version},
        },
        "dashboard_stats": dashboard_stats,
    }


@router.get("/system/engines")
def system_engines(request: Request) -> dict[str, Any]:
    p = get_paths(request)
    return {"engines": get_engines_status(p)}


@router.post("/system/cleanup")
def system_cleanup(request: Request) -> dict[str, Any]:
    m = get_manager(request)
    cleaned = m.cleanup_temp_files(clear_staged=True)
    return {"cleaned": cleaned, "dashboard_stats": m.get_dashboard_stats()}


@router.get("/settings")
def get_settings_route(request: Request) -> dict[str, Any]:
    p = get_paths(request)
    return {
        "settings": load_settings(p),
        "data_dir": str(p.data_dir),
        "jobs_dir": str(p.jobs_dir),
        "engines": get_engines_status(p),
        "media_tools": get_media_tools_status(),
        "clarity_presets": CLARITY_PRESETS,
    }


@router.post("/settings")
def update_settings_route(payload: dict[str, Any], request: Request) -> dict[str, Any]:
    p = get_paths(request)
    for section, model_cls in (
        ("image", ImageJobOptions),
        ("video", VideoJobOptions),
        ("edit", EditOptions),
        ("app", AppSettingsSchema),
    ):
        if section in payload:
            if not isinstance(payload[section], dict):
                raise HTTPException(
                    status_code=400, detail=f"'{section}' settings must be a JSON object."
                )
            try:
                payload[section] = model_cls(**payload[section]).model_dump()
            except ValidationError as exc:
                raise HTTPException(status_code=400, detail=json.loads(exc.json())) from exc
    updated = save_settings(payload, p)
    return {"settings": updated}


@router.post("/engines/reinstall")
def reinstall_engines_route(request: Request) -> dict[str, Any]:
    import clearframe.server as srv

    p = get_paths(request)
    try:
        srv.ensure_all_engines(p, force=True)
    except EngineError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"engines": get_engines_status(p)}
