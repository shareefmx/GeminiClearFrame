import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.db import Job, get_db
from app.models.schemas import InspectResponse
from app.services.events import append_job_event
from app.services.pipeline import run_inspection_job
from app.services.storage import purge_expired_files, store_upload

router = APIRouter(tags=["inspect"])


@router.post("/inspect", response_model=InspectResponse, status_code=202)
async def inspect_media(
    file: Annotated[UploadFile, File(...)],
    background_tasks: BackgroundTasks,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> InspectResponse:
    purge_expired_files(db, settings)
    stored = await store_upload(file, settings)

    job_id = str(uuid.uuid4())
    job = Job(
        id=job_id,
        filename=stored.filename,
        mime=stored.mime,
        size=stored.size,
        sha256=stored.sha256,
        status="queued",
        storage_key=stored.storage_key,
    )
    db.add(job)
    db.commit()

    append_job_event(
        db=db,
        job_id=job_id,
        level="info",
        step="upload",
        message=f"Validated {stored.mime} ({stored.size} bytes) and computed SHA-256.",
        progress=15,
    )

    background_tasks.add_task(run_inspection_job, job_id, settings)
    return InspectResponse(jobId=job_id)
