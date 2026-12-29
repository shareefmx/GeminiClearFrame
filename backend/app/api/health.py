import contextlib
import importlib.metadata
import shutil
import subprocess
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends

from app.adapters.image_adapter import check_image_adapter_status
from app.adapters.video_adapter import check_video_adapter_status
from app.core.config import Settings, get_settings
from app.models.schemas import HealthResponse, StorageStatus, ToolStatus

router = APIRouter(tags=["health"])


def _check_c2pa() -> ToolStatus:
    try:
        import c2pa  # noqa: F401

        try:
            ver = importlib.metadata.version("c2pa-python")
        except importlib.metadata.PackageNotFoundError:
            ver = getattr(c2pa, "__version__", "installed")
        return ToolStatus(available=True, version=ver, detail="c2pa-python ready")
    except Exception as exc:
        return ToolStatus(available=False, version=None, detail=f"c2pa unavailable: {exc}")


def _check_cli_tool(binary: str, args: list[str], timeout: int) -> ToolStatus:
    resolved = shutil.which(binary)
    if not resolved:
        return ToolStatus(available=False, version=None, detail=f"{binary} not found in PATH")
    try:
        proc = subprocess.run(  # noqa: S603
            [resolved, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ToolStatus(available=False, version=None, detail=f"{binary} timed out")
    except OSError as exc:
        return ToolStatus(available=False, version=None, detail=f"{binary} error: {exc}")

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip().splitlines()
        msg = err[0] if err else f"exit code {proc.returncode}"
        return ToolStatus(available=False, version=None, detail=msg)

    first_line = (proc.stdout or "").strip().splitlines()
    version = first_line[0].strip() if first_line else "installed"
    return ToolStatus(available=True, version=version, detail="ready")


def _check_gpu_status() -> ToolStatus:
    with contextlib.suppress(Exception):
        import cv2

        if hasattr(cv2, "cuda") and cv2.cuda.getCudaEnabledDeviceCount() > 0:
            return ToolStatus(available=True, version="CUDA", detail="OpenCV CUDA enabled")
    return ToolStatus(
        available=False, version="CPU", detail="CPU execution active (no GPU accelerator)"
    )


def _dir_size(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


@router.get("/health", response_model=HealthResponse)
def get_health(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    c2pa_status = _check_c2pa()
    exiftool_status = _check_cli_tool(
        settings.exiftool_bin, ["-ver"], settings.subprocess_timeout_seconds
    )
    ffprobe_status = _check_cli_tool(
        settings.ffprobe_bin, ["-version"], settings.subprocess_timeout_seconds
    )
    ffmpeg_status = _check_cli_tool(
        settings.ffmpeg_bin, ["-version"], settings.subprocess_timeout_seconds
    )
    image_engine_status = check_image_adapter_status(settings)
    video_engine_status = check_video_adapter_status(settings)
    gpu_status = _check_gpu_status()

    storage_ready = settings.uploads_dir.exists() and settings.outputs_dir.exists()
    storage_status = StorageStatus(
        ready=storage_ready,
        uploads_bytes=_dir_size(settings.uploads_dir),
        outputs_bytes=_dir_size(settings.outputs_dir),
        retained_hours=settings.retention_hours,
    )

    all_ok = (
        c2pa_status.available
        and exiftool_status.available
        and ffprobe_status.available
        and ffmpeg_status.available
        and storage_ready
    )

    return HealthResponse(
        status="ok" if all_ok else "degraded",
        app=settings.app_name,
        subtitle=settings.app_subtitle,
        version=settings.app_version,
        c2pa=c2pa_status,
        exiftool=exiftool_status,
        ffprobe=ffprobe_status,
        ffmpeg=ffmpeg_status,
        image_engine=image_engine_status,
        video_engine=video_engine_status,
        gpu=gpu_status,
        storage=storage_status,
    )
