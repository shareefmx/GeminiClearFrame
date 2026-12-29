import contextlib
import hashlib
import logging
import os
import tempfile
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.db import Job
from app.services.validate import (
    DetectedFileType,
    detect_magic_type,
    sanitize_filename,
    validate_size_limit,
    verify_image_integrity,
)

logger = logging.getLogger(__name__)

_CHUNK_SIZE = 1024 * 1024  # 1 MB


@dataclass(frozen=True)
class StoredUpload:
    filename: str
    mime: str
    kind: str
    size: int
    sha256: str
    storage_key: str
    path: Path


def _ensure_contained(target: Path, root: Path) -> Path:
    resolved_root = root.resolve()
    resolved_target = target.resolve()
    if not resolved_target.is_relative_to(resolved_root):
        raise AppError(
            code="INVALID_PATH",
            message="Invalid storage path reference.",
            hint="Contact administrator or retry the operation.",
            status_code=400,
        )
    return resolved_target


def resolve_upload_path(settings: Settings, storage_key: str) -> Path:
    safe_name = os.path.basename(storage_key)
    if safe_name != storage_key or not safe_name:
        raise AppError(
            code="INVALID_PATH",
            message="Invalid upload reference.",
            hint="Retry uploading the file.",
            status_code=400,
        )
    return _ensure_contained(settings.uploads_dir / safe_name, settings.uploads_dir)


def resolve_output_path(settings: Settings, output_name: str) -> Path:
    safe_name = os.path.basename(output_name)
    if safe_name != output_name or not safe_name:
        raise AppError(
            code="INVALID_PATH",
            message="Invalid output reference.",
            hint="Re-run privacy cleanup to generate a new output.",
            status_code=400,
        )
    return _ensure_contained(settings.outputs_dir / safe_name, settings.outputs_dir)


def resolve_frame_path(settings: Settings, job_id: str, frame_name: str) -> Path:
    safe_job = os.path.basename(job_id)
    safe_frame = os.path.basename(frame_name)
    if safe_job != job_id or safe_frame != frame_name or not safe_job or not safe_frame:
        raise AppError(
            code="INVALID_PATH",
            message="Invalid frame path reference.",
            hint="Verify the job ID and frame name.",
            status_code=400,
        )
    return _ensure_contained(settings.frames_dir / safe_job / safe_frame, settings.frames_dir)


def compute_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


async def store_upload(upload: UploadFile, settings: Settings) -> StoredUpload:
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    clean_name = sanitize_filename(upload.filename)

    hasher = hashlib.sha256()
    total_bytes = 0
    detected: DetectedFileType | None = None
    first_chunks = bytearray()

    fd, tmp_name = tempfile.mkstemp(prefix=".upload_", dir=settings.uploads_dir)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out_file:
            while True:
                chunk = await upload.read(_CHUNK_SIZE)
                if not chunk:
                    break

                if detected is None:
                    first_chunks.extend(chunk)
                    if len(first_chunks) >= 64:
                        detected = detect_magic_type(bytes(first_chunks[:64]), clean_name)

                total_bytes += len(chunk)
                max_cap = (
                    settings.max_image_size_bytes
                    if (detected and detected.kind == "image")
                    else settings.max_video_size_bytes
                )
                if total_bytes > max_cap:
                    kind = detected.kind if detected else "video"
                    validate_size_limit(total_bytes, kind, settings)

                hasher.update(chunk)
                out_file.write(chunk)

        if total_bytes == 0:
            raise AppError(
                code="EMPTY_FILE",
                message="Uploaded file is empty.",
                hint="Select a non-empty image or video file.",
                status_code=400,
            )

        if detected is None:
            detected = detect_magic_type(bytes(first_chunks), clean_name)

        validate_size_limit(total_bytes, detected.kind, settings)

        if detected.kind == "image":
            verify_image_integrity(tmp_path.read_bytes(), detected.mime)

        storage_key = f"{uuid.uuid4().hex}{detected.extension}"
        final_path = resolve_upload_path(settings, storage_key)
        tmp_path.replace(final_path)

        return StoredUpload(
            filename=clean_name,
            mime=detected.mime,
            kind=detected.kind,
            size=total_bytes,
            sha256=hasher.hexdigest(),
            storage_key=storage_key,
            path=final_path,
        )
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def delete_job_files(settings: Settings, job: Job) -> None:
    if job.storage_key:
        try:
            upload_path = resolve_upload_path(settings, job.storage_key)
            upload_path.unlink(missing_ok=True)
        except AppError:
            logger.warning("Skipping invalid upload key during delete for job %s", job.id)

    for out in job.outputs:
        try:
            out_path = resolve_output_path(settings, out.path)
            out_path.unlink(missing_ok=True)
        except AppError:
            logger.warning("Skipping invalid output path during delete for job %s", job.id)

    frames_job_dir = settings.frames_dir / os.path.basename(job.id)
    if frames_job_dir.exists() and frames_job_dir.resolve().is_relative_to(
        settings.frames_dir.resolve()
    ):
        for frame in frames_job_dir.iterdir():
            if frame.is_file():
                frame.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            frames_job_dir.rmdir()


def purge_expired_files(db: Session, settings: Settings) -> int:
    cutoff = datetime.now(UTC) - timedelta(hours=settings.retention_hours)
    expired_jobs = db.query(Job).filter(Job.created_at < cutoff).all()
    removed = 0
    for job in expired_jobs:
        delete_job_files(settings, job)
        job.storage_key = None
        removed += 1

    # Also sweep any orphan files in uploads/outputs older than cutoff
    cutoff_ts = cutoff.timestamp()
    for folder in (settings.uploads_dir, settings.outputs_dir):
        if not folder.exists():
            continue
        for item in folder.iterdir():
            if item.is_file():
                try:
                    if item.stat().st_mtime < cutoff_ts:
                        item.unlink(missing_ok=True)
                except OSError:
                    pass

    if removed:
        db.commit()
    return removed
