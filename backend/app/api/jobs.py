import asyncio
import csv
import io
import json
from collections.abc import AsyncGenerator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.models.db import Job, JobEvent, get_db, get_session_factory
from app.models.schemas import (
    C2paSummarySchema,
    CleanRequest,
    CleanResponse,
    DeleteJobResponseSchema,
    EventItem,
    EvidenceItem,
    JobDetailResponse,
    PrivacyPreviewResponseSchema,
    SampledFrameSchema,
    WatermarkSummarySchema,
)
from app.services.cleanup import clean_job_metadata, preview_cleanup_fields
from app.services.storage import (
    delete_job_files,
    resolve_frame_path,
    resolve_output_path,
    resolve_upload_path,
)
from app.services.verdict import NO_MARKERS_DISCLAIMER

router = APIRouter(tags=["jobs"])


def _event_to_schema(ev: JobEvent) -> EventItem:
    return EventItem(
        seq=ev.seq,
        time=ev.created_at,
        level=ev.level,  # type: ignore[arg-type]
        step=ev.step,
        message=ev.message,
        progress=ev.progress,
    )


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
    events = [_event_to_schema(ev) for ev in job.events]

    c2pa_summary = C2paSummarySchema(**json.loads(job.c2pa_json)) if job.c2pa_json else None
    metadata_dict = json.loads(job.metadata_json) if job.metadata_json else {}
    technical_dict = json.loads(job.technical_json) if job.technical_json else {}
    watermark_summary = (
        WatermarkSummarySchema(**json.loads(job.watermark_json)) if job.watermark_json else None
    )
    frames = [
        SampledFrameSchema(**item)
        for item in (json.loads(job.frames_json) if job.frames_json else [])
    ]
    latest_out = job.outputs[-1].path if job.outputs else None

    return JobDetailResponse(
        id=job.id,
        batch_id=job.batch_id,
        filename=job.filename,
        mime=job.mime,
        size=job.size,
        sha256=job.sha256,
        status=job.status,  # type: ignore[arg-type]
        operation=job.operation,
        verdict=job.verdict,  # type: ignore[arg-type]
        duration_ms=job.duration_ms,
        explanation=job.explanation,
        created_at=job.created_at,
        evidence=evidence,
        events=events,
        c2pa=c2pa_summary,
        metadata=metadata_dict,
        technical=technical_dict,
        watermark=watermark_summary,
        frames=frames,
        has_output=len(job.outputs) > 0,
        output_filename=latest_out,
        error_message=job.error_message,
    )


@router.get("/jobs/{job_id}/events")
async def stream_job_events(
    job_id: str,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    since_seq: Annotated[int, Query(ge=0)] = 0,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
) -> StreamingResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise AppError(
            code="JOB_NOT_FOUND",
            message=f"Inspection job '{job_id}' was not found.",
            hint="Check the job ID or inspect a new file.",
            status_code=404,
        )

    cursor = since_seq
    if last_event_id and last_event_id.isdigit():
        cursor = max(cursor, int(last_event_id))

    session_factory = get_session_factory(settings)

    async def event_stream() -> AsyncGenerator[str, None]:
        nonlocal cursor
        idle_ticks = 0
        while True:
            with session_factory() as session:
                current_job = session.get(Job, job_id)
                if current_job is None:
                    break

                new_events = (
                    session.query(JobEvent)
                    .filter(JobEvent.job_id == job_id, JobEvent.seq > cursor)
                    .order_by(JobEvent.seq.asc())
                    .all()
                )
                for ev in new_events:
                    payload = _event_to_schema(ev).model_dump_json()
                    cursor = ev.seq
                    yield f"id: {ev.seq}\nevent: job_event\ndata: {payload}\n\n"
                    idle_ticks = 0

                if current_job.status in {"completed", "failed", "cancelled"} and not new_events:
                    done_payload = json.dumps({"status": current_job.status, "seq": cursor})
                    yield f"event: done\ndata: {done_payload}\n\n"
                    break

            idle_ticks += 1
            if idle_ticks % 40 == 0:
                yield ": keepalive\n\n"
            await asyncio.sleep(0.15)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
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


@router.get("/jobs/{job_id}/frames/{frame_name}")
def get_job_frame(
    job_id: str,
    frame_name: str,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    job = db.get(Job, job_id)
    if job is None:
        raise AppError(
            code="JOB_NOT_FOUND",
            message=f"Inspection job '{job_id}' was not found.",
            hint="Verify the job ID.",
            status_code=404,
        )
    frame_path = resolve_frame_path(settings, job_id, frame_name)
    if not frame_path.exists():
        raise AppError(
            code="FRAME_NOT_FOUND",
            message=f"Sampled frame '{frame_name}' was not found.",
            hint="Re-run video analysis to extract timeline frames.",
            status_code=404,
        )
    return FileResponse(
        path=frame_path,
        media_type="image/png",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/jobs/{job_id}/report")
def export_job_report(
    job_id: str,
    db: Annotated[Session, Depends(get_db)],
    format: Annotated[Literal["json", "csv"], Query()] = "json",
) -> Response:
    detail = get_job(job_id=job_id, db=db)
    safe_base = "".join(c if c.isalnum() or c in "._-" else "_" for c in detail.filename)

    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["section", "key", "value", "strength"])
        writer.writerow(["job", "id", detail.id, ""])
        writer.writerow(["job", "filename", detail.filename, ""])
        writer.writerow(["job", "mime", detail.mime, ""])
        writer.writerow(["job", "sha256", detail.sha256, ""])
        writer.writerow(["job", "verdict", detail.verdict or "", ""])
        writer.writerow(["notice", "limitations", NO_MARKERS_DISCLAIMER, ""])
        for ev in detail.evidence:
            writer.writerow([f"evidence:{ev.source}", ev.field, ev.value, ev.strength])
        for k, v in sorted(detail.metadata.items()):
            writer.writerow(["metadata", k, v if isinstance(v, str) else json.dumps(v), "unsigned"])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_base}_report.csv"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    report = {
        "schema_version": "1.1",
        "app": "MediaLens",
        "job": {
            "id": detail.id,
            "filename": detail.filename,
            "mime": detail.mime,
            "size": detail.size,
            "sha256": detail.sha256,
            "status": detail.status,
            "operation": detail.operation,
            "duration_ms": detail.duration_ms,
            "created_at": detail.created_at.isoformat(),
        },
        "verdict": detail.verdict,
        "explanation": detail.explanation,
        "limitations_notice": NO_MARKERS_DISCLAIMER,
        "technical": detail.technical,
        "c2pa": detail.c2pa.model_dump() if detail.c2pa else None,
        "watermark": detail.watermark.model_dump() if detail.watermark else None,
        "evidence": [item.model_dump() for item in detail.evidence],
        "metadata": detail.metadata,
        "frames": [frame.model_dump() for frame in detail.frames],
        "events": [json.loads(ev.model_dump_json()) for ev in detail.events],
    }
    return JSONResponse(
        content=report,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_base}_report.json"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/jobs/{job_id}", response_model=DeleteJobResponseSchema)
def delete_job(
    job_id: str,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    delete_files: Annotated[bool, Query()] = True,
) -> DeleteJobResponseSchema:
    job = db.get(Job, job_id)
    if job is None:
        raise AppError(
            code="JOB_NOT_FOUND",
            message=f"Inspection job '{job_id}' was not found.",
            hint="It may already have been deleted.",
            status_code=404,
        )

    if delete_files:
        delete_job_files(settings, job)
    db.delete(job)
    db.commit()
    return DeleteJobResponseSchema(deleted=True, id=job_id, files_deleted=delete_files)


@router.get("/jobs/{job_id}/privacy-preview", response_model=PrivacyPreviewResponseSchema)
def privacy_preview(
    job_id: str,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> PrivacyPreviewResponseSchema:
    return preview_cleanup_fields(job_id=job_id, settings=settings, db=db)


@router.post("/jobs/{job_id}/clean", response_model=CleanResponse)
def clean_job(
    job_id: str,
    payload: CleanRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> CleanResponse:
    return clean_job_metadata(
        job_id=job_id,
        categories=payload.remove,
        settings=settings,
        db=db,
    )


@router.get("/jobs/{job_id}/download")
def download_cleaned_job(
    job_id: str,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    job = db.get(Job, job_id)
    if job is None or not job.outputs:
        raise AppError(
            code="OUTPUT_NOT_FOUND",
            message="No verified cleaned output exists for this job.",
            hint="Run privacy cleanup on an eligible non-C2PA file first.",
            status_code=404,
        )

    latest = job.outputs[-1]
    out_path = resolve_output_path(settings, latest.path)
    if not out_path.exists():
        raise AppError(
            code="OUTPUT_NOT_FOUND",
            message="Cleaned output file is no longer available on disk.",
            hint="Run privacy cleanup again to regenerate the file.",
            status_code=404,
        )

    safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in job.filename)
    return FileResponse(
        path=out_path,
        media_type=job.mime,
        filename=f"cleaned_{safe_name}",
        headers={"X-Content-Type-Options": "nosniff"},
    )
