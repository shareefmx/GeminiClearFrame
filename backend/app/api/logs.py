import asyncio
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, time
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.models.db import Job, JobEvent, get_db, get_session_factory
from app.models.schemas import EventLevel, LogEntrySchema, LogsResponseSchema

router = APIRouter(tags=["logs"])


def _parse_iso(raw: str, end_of_day: bool = False) -> datetime:
    try:
        if len(raw) == 10:
            d = datetime.strptime(raw, "%Y-%m-%d").date()
            return datetime.combine(
                d, time(23, 59, 59, 999999) if end_of_day else time(0, 0, 0), tzinfo=UTC
            )
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except ValueError as exc:
        raise AppError("INVALID_DATE", f"Invalid date '{raw}'.", "Use YYYY-MM-DD.", 400) from exc


@router.get("/logs", response_model=LogsResponseSchema)
def list_logs(
    db: Annotated[Session, Depends(get_db)],
    severity: Annotated[EventLevel | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=128)] = None,
    job_id: Annotated[str | None, Query()] = None,
    date_from: Annotated[str | None, Query()] = None,
    date_to: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> LogsResponseSchema:
    query = db.query(JobEvent, Job.filename).join(Job, JobEvent.job_id == Job.id)

    if severity is not None:
        query = query.filter(JobEvent.level == severity)
    if job_id:
        query = query.filter(JobEvent.job_id == job_id)
    if search and search.strip():
        needle = f"%{search.strip()}%"
        query = query.filter(
            or_(
                JobEvent.message.ilike(needle),
                JobEvent.step.ilike(needle),
                Job.filename.ilike(needle),
            )
        )
    if date_from:
        query = query.filter(JobEvent.created_at >= _parse_iso(date_from, end_of_day=False))
    if date_to:
        query = query.filter(JobEvent.created_at <= _parse_iso(date_to, end_of_day=True))

    total = query.count()
    rows = query.order_by(JobEvent.id.desc()).limit(limit).all()

    items = [
        LogEntrySchema(
            id=ev.id,
            job_id=ev.job_id,
            filename=fname,
            seq=ev.seq,
            time=ev.created_at,
            level=ev.level,  # type: ignore[arg-type]
            step=ev.step,
            message=ev.message,
            progress=ev.progress,
        )
        for ev, fname in reversed(rows)
    ]
    return LogsResponseSchema(items=items, total=total)


@router.get("/logs/stream")
async def stream_global_logs(
    settings: Annotated[Settings, Depends(get_settings)],
    since_id: Annotated[int, Query(ge=0)] = 0,
) -> StreamingResponse:
    session_factory = get_session_factory(settings)

    async def event_stream() -> AsyncGenerator[str, None]:
        cursor = since_id
        ticks = 0
        while True:
            with session_factory() as db:
                rows = (
                    db.query(JobEvent, Job.filename)
                    .join(Job, JobEvent.job_id == Job.id)
                    .filter(JobEvent.id > cursor)
                    .order_by(JobEvent.id.asc())
                    .limit(100)
                    .all()
                )
                for ev, fname in rows:
                    cursor = ev.id
                    entry = LogEntrySchema(
                        id=ev.id,
                        job_id=ev.job_id,
                        filename=fname,
                        seq=ev.seq,
                        time=ev.created_at,
                        level=ev.level,  # type: ignore[arg-type]
                        step=ev.step,
                        message=ev.message,
                        progress=ev.progress,
                    )
                    yield f"id: {ev.id}\nevent: log_entry\ndata: {entry.model_dump_json()}\n\n"
                    ticks = 0

            ticks += 1
            if ticks % 30 == 0:
                yield ": keepalive\n\n"
            await asyncio.sleep(0.35)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
