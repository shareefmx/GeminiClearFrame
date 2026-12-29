from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.models.db import Job, get_db
from app.models.schemas import EventItem, EvidenceItem, JobDetailResponse
from app.services.storage import resolve_upload_path

router = APIRouter(tags=["jobs"])


@router.get("/jobs/{job_id}", response_model=JobDetailResponse)
def get_job(
    job_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> JobDetailResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise AppError(
            code="JOB_NOT_FOUND",
            message=f"Inspection job '{job_id}' was not found.",
            hint="Check the job ID or inspect a new file.",
            status_code=404,
        )

    evidence = [
        EvidenceItem(
            source=item.source,  # type: ignore[arg-type]
            field=item.field,
            value=item.value,
            strength=item.strength,  # type: ignore[arg-type]
        )
        for item in job.evidence_items
    ]
    events = [
        EventItem(
            seq=ev.seq,
            time=ev.created_at,
            level=ev.level,  # type: ignore[arg-type]
            step=ev.step,
            message=ev.message,
            progress=ev.progress,
        )
        for ev in job.events
    ]

    return JobDetailResponse(
        id=job.id,
        filename=job.filename,
        mime=job.mime,
        size=job.size,
        sha256=job.sha256,
        status=job.status,  # type: ignore[arg-type]
        verdict=job.verdict,  # type: ignore[arg-type]
        explanation=job.explanation,
        created_at=job.created_at,
        evidence=evidence,
        events=events,
        has_output=len(job.outputs) > 0,
        error_message=job.error_message,
    )


@router.get("/jobs/{job_id}/media")
def get_job_media(
    job_id: str,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    job = db.get(Job, job_id)
    if job is None or not job.storage_key:
        raise AppError(
            code="MEDIA_NOT_FOUND",
            message="Original media file is no longer available.",
            hint="Uploads expire automatically after the retention period or deletion.",
            status_code=404,
        )

    path = resolve_upload_path(settings, job.storage_key)
    if not path.exists():
        raise AppError(
            code="MEDIA_NOT_FOUND",
            message="Stored media file could not be located.",
            hint="Re-upload the media file to inspect it again.",
            status_code=404,
        )

    return FileResponse(
        path=path,
        media_type=job.mime,
        headers={"X-Content-Type-Options": "nosniff"},
    )
