from datetime import UTC, datetime, time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.db import Job, JobEvent, get_db
from app.models.schemas import (
    HistoryItemSchema,
    HistoryResponseSchema,
    HistoryStatsSchema,
    RecentActivitySchema,
    VerdictType,
)

router = APIRouter(tags=["history"])


def _parse_iso_date(raw: str, end_of_day: bool = False) -> datetime:
    try:
        if len(raw) == 10:
            parsed_date = datetime.strptime(raw, "%Y-%m-%d").date()
            t = time(23, 59, 59, 999999) if end_of_day else time(0, 0, 0)
            return datetime.combine(parsed_date, t, tzinfo=UTC)
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except ValueError as exc:
        raise AppError(
            code="INVALID_DATE",
            message=f"Invalid date filter '{raw}'.",
            hint="Use YYYY-MM-DD or ISO-8601 datetime format.",
            status_code=400,
        ) from exc


@router.get("/history", response_model=HistoryResponseSchema)
def list_history(
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query(max_length=128)] = None,
    verdict: Annotated[VerdictType | None, Query()] = None,
    date_from: Annotated[str | None, Query()] = None,
    date_to: Annotated[str | None, Query()] = None,
    sort_by: Annotated[
        Literal["created_at", "filename", "size", "verdict"], Query()
    ] = "created_at",
    sort_dir: Annotated[Literal["asc", "desc"], Query()] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
) -> HistoryResponseSchema:
    query = db.query(Job)

    if search and search.strip():
        needle = f"%{search.strip()}%"
        query = query.filter(or_(Job.filename.ilike(needle), Job.sha256.ilike(needle)))

    if verdict is not None:
        query = query.filter(Job.verdict == verdict)

    if date_from:
        query = query.filter(Job.created_at >= _parse_iso_date(date_from, end_of_day=False))

    if date_to:
        query = query.filter(Job.created_at <= _parse_iso_date(date_to, end_of_day=True))

    sort_col = {
        "created_at": Job.created_at,
        "filename": Job.filename,
        "size": Job.size,
        "verdict": Job.verdict,
    }[sort_by]
    order_expr = sort_col.asc() if sort_dir == "asc" else sort_col.desc()

    total = query.count()
    rows = (
        query.order_by(order_expr, Job.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = [
        HistoryItemSchema(
            id=row.id,
            filename=row.filename,
            mime=row.mime,
            size=row.size,
            sha256=row.sha256,
            status=row.status,  # type: ignore[arg-type]
            verdict=row.verdict,  # type: ignore[arg-type]
            created_at=row.created_at,
            has_output=len(row.outputs) > 0,
        )
        for row in rows
    ]

    # Real database statistics across all stored jobs
    verdict_counts = dict(db.query(Job.verdict, func.count(Job.id)).group_by(Job.verdict).all())
    stats = HistoryStatsSchema(
        total_inspected=db.query(func.count(Job.id)).scalar() or 0,
        ai_generated=int(verdict_counts.get("ai_generated", 0)),
        ai_edited=int(verdict_counts.get("ai_edited", 0)),
        likely_ai_generated=int(verdict_counts.get("likely_ai_generated", 0)),
        could_not_verify=int(verdict_counts.get("could_not_verify", 0)),
        no_markers_found=int(verdict_counts.get("no_markers_found", 0)),
    )

    recent_rows = (
        db.query(JobEvent, Job.filename)
        .join(Job, JobEvent.job_id == Job.id)
        .order_by(JobEvent.created_at.desc(), JobEvent.id.desc())
        .limit(8)
        .all()
    )
    recent_activity = [
        RecentActivitySchema(
            job_id=ev.job_id,
            filename=fname,
            level=ev.level,  # type: ignore[arg-type]
            step=ev.step,
            message=ev.message,
            created_at=ev.created_at,
        )
        for ev, fname in recent_rows
    ]

    return HistoryResponseSchema(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        stats=stats,
        recent_activity=recent_activity,
    )
