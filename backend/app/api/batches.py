import contextlib
import json
import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.models.db import Batch, Job, get_db
from app.models.schemas import BatchSummarySchema, HistoryItemSchema
from app.services.events import append_job_event
from app.services.pipeline import run_inspection_job
from app.services.storage import purge_expired_files, store_upload

router = APIRouter(tags=["batches"])


def _batch_to_schema(batch: Batch) -> BatchSummarySchema:
    items = []
    for row in batch.jobs:
        wm_detected = False
        if row.watermark_json:
            with contextlib.suppress(json.JSONDecodeError):
                wm_detected = bool(json.loads(row.watermark_json).get("detected"))
        items.append(
            HistoryItemSchema(
                id=row.id,
                batch_id=row.batch_id,
                filename=row.filename,
                mime=row.mime,
                size=row.size,
                sha256=row.sha256,
                status=row.status,  # type: ignore[arg-type]
                operation=row.operation,
                verdict=row.verdict,  # type: ignore[arg-type]
                duration_ms=row.duration_ms,
                watermark_detected=wm_detected,
                created_at=row.created_at,
                has_output=len(row.outputs) > 0,
                output_filename=row.outputs[-1].path if row.outputs else None,
            )
        )
    return BatchSummarySchema(
        id=batch.id,
        name=batch.name,
        status=batch.status,  # type: ignore[arg-type]
        total_files=batch.total_files,
        completed_files=batch.completed_files,
        failed_files=batch.failed_files,
        created_at=batch.created_at,
        jobs=items,
    )


@router.post("/batches", response_model=BatchSummarySchema, status_code=202)
async def create_batch(
    files: Annotated[list[UploadFile], File(...)],
    background_tasks: BackgroundTasks,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    name: Annotated[str, Form()] = "Media Batch",
) -> BatchSummarySchema:
    if not files:
        raise AppError(
            code="EMPTY_BATCH",
            message="No files provided for batch processing.",
            hint="Select one or more supported images or videos.",
            status_code=400,
        )

    purge_expired_files(db, settings)
    batch_id = str(uuid.uuid4())
    batch = Batch(
        id=batch_id,
        name=(name.strip() or "Media Batch")[:200],
        status="running",
        total_files=len(files),
        completed_files=0,
        failed_files=0,
    )
    db.add(batch)
    db.commit()

    created_job_ids: list[str] = []
    for upload in files:
        try:
            stored = await store_upload(upload, settings)
            job_id = str(uuid.uuid4())
            job = Job(
                id=job_id,
                batch_id=batch_id,
                filename=stored.filename,
                mime=stored.mime,
                size=stored.size,
                sha256=stored.sha256,
                status="queued",
                operation="batch_inspect",
                storage_key=stored.storage_key,
            )
            db.add(job)
            db.commit()
            append_job_event(
                db=db,
                job_id=job_id,
                level="info",
                step="upload",
                message=f"Batch item validated ({stored.mime}, {stored.size} bytes).",
                progress=15,
            )
            created_job_ids.append(job_id)
        except AppError as exc:
            job_id = str(uuid.uuid4())
            job = Job(
                id=job_id,
                batch_id=batch_id,
                filename=upload.filename or "invalid_file",
                mime=upload.content_type or "application/octet-stream",
                size=0,
                sha256="0" * 64,
                status="failed",
                operation="batch_inspect",
                error_message=exc.message,
            )
            db.add(job)
            batch.failed_files += 1
            db.commit()
            append_job_event(
                db=db,
                job_id=job_id,
                level="error",
                step="upload",
                message=f"Validation failed: {exc.message}",
                progress=100,
            )

    for jid in created_job_ids:
        background_tasks.add_task(run_inspection_job, jid, settings)

    if not created_job_ids:
        batch.status = "failed"
        db.commit()

    db.refresh(batch)
    return _batch_to_schema(batch)


@router.get("/batches", response_model=list[BatchSummarySchema])
def list_batches(db: Annotated[Session, Depends(get_db)]) -> list[BatchSummarySchema]:
    batches = db.query(Batch).order_by(Batch.created_at.desc()).limit(25).all()
    return [_batch_to_schema(b) for b in batches]


@router.get("/batches/{batch_id}", response_model=BatchSummarySchema)
def get_batch(batch_id: str, db: Annotated[Session, Depends(get_db)]) -> BatchSummarySchema:
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise AppError(
            code="BATCH_NOT_FOUND",
            message=f"Batch '{batch_id}' was not found.",
            hint="Verify the batch ID.",
            status_code=404,
        )
    return _batch_to_schema(batch)


@router.post("/batches/{batch_id}/pause", response_model=BatchSummarySchema)
def pause_batch(batch_id: str, db: Annotated[Session, Depends(get_db)]) -> BatchSummarySchema:
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise AppError("BATCH_NOT_FOUND", "Batch not found.", "Check batch ID.", 404)
    if batch.status in {"queued", "running"}:
        batch.status = "paused"
        db.commit()
    db.refresh(batch)
    return _batch_to_schema(batch)


@router.post("/batches/{batch_id}/resume", response_model=BatchSummarySchema)
def resume_batch(
    batch_id: str,
    background_tasks: BackgroundTasks,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> BatchSummarySchema:
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise AppError("BATCH_NOT_FOUND", "Batch not found.", "Check batch ID.", 404)
    if batch.status == "paused":
        batch.status = "running"
        db.commit()
        for job in batch.jobs:
            if job.status == "queued" and job.storage_key:
                background_tasks.add_task(run_inspection_job, job.id, settings)
    db.refresh(batch)
    return _batch_to_schema(batch)


@router.post("/batches/{batch_id}/cancel", response_model=BatchSummarySchema)
def cancel_batch(batch_id: str, db: Annotated[Session, Depends(get_db)]) -> BatchSummarySchema:
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise AppError("BATCH_NOT_FOUND", "Batch not found.", "Check batch ID.", 404)
    batch.status = "cancelled"
    for job in batch.jobs:
        if job.status in {"queued", "running"}:
            job.status = "cancelled"
            append_job_event(
                db,
                job.id,
                level="warning",
                step="cancelled",
                message="Job cancelled by user.",
                progress=100,
            )
    db.commit()
    db.refresh(batch)
    return _batch_to_schema(batch)


@router.post("/batches/{batch_id}/retry", response_model=BatchSummarySchema)
def retry_batch(
    batch_id: str,
    background_tasks: BackgroundTasks,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> BatchSummarySchema:
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise AppError("BATCH_NOT_FOUND", "Batch not found.", "Check batch ID.", 404)

    retried = 0
    for job in batch.jobs:
        if job.status in {"failed", "cancelled"} and job.storage_key:
            job.status = "queued"
            job.error_message = None
            retried += 1
            background_tasks.add_task(run_inspection_job, job.id, settings)

    if retried > 0:
        batch.status = "running"
        batch.failed_files = sum(1 for j in batch.jobs if j.status == "failed")
        db.commit()

    db.refresh(batch)
    return _batch_to_schema(batch)
