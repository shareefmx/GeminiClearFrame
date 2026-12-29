import contextlib
import json
from collections import Counter
from datetime import UTC, datetime, time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.db import Job, JobEvent, OutputFile, get_db
from app.models.schemas import (
    DailyActivitySchema,
    FileTypeCountSchema,
    HistoryItemSchema,
    HistoryResponseSchema,
    HistoryStatsSchema,
    RecentActivitySchema,
    VerdictType,
)

router = APIRouter(tags=["history"])

_MIME_TO_LABEL = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
    "image/tiff": "TIFF",
    "image/bmp": "BMP",
    "image/heic": "HEIC",
    "video/mp4": "MP4",
    "video/quicktime": "MOV",
    "video/x-matroska": "MKV",
    "video/webm": "WEBM",
    "video/x-msvideo": "AVI",
}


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


def _compute_dashboard_aggregates(
    db: Session,
) -> tuple[
    HistoryStatsSchema,
    list[FileTypeCountSchema],
    list[DailyActivitySchema],
    list[RecentActivitySchema],
]:
    all_jobs = db.query(Job).all()
    verdict_counts = Counter(j.verdict for j in all_jobs if j.verdict)

    images_count = sum(1 for j in all_jobs if j.mime.startswith("image/"))
    videos_count = sum(1 for j in all_jobs if j.mime.startswith("video/"))

    wm_count = 0
    c2pa_count = 0
    type_counter: Counter[str] = Counter()
    day_counter: Counter[str] = Counter()

    for j in all_jobs:
        if j.watermark_json:
            try:
                if json.loads(j.watermark_json).get("detected"):
                    wm_count += 1
            except json.JSONDecodeError:
                pass
        if j.c2pa_json:
            try:
                if json.loads(j.c2pa_json).get("manifest_present"):
                    c2pa_count += 1
            except json.JSONDecodeError:
                pass
        label = _MIME_TO_LABEL.get(j.mime, j.mime.split("/")[-1].upper())
        type_counter[label] += 1
        day_counter[j.created_at.strftime("%Y-%m-%d")] += 1

    cleanups_count = db.query(func.count(OutputFile.id)).scalar() or 0

    stats = HistoryStatsSchema(
        total_inspected=len(all_jobs),
        images_analyzed=images_count,
        videos_analyzed=videos_count,
        ai_generated=int(verdict_counts.get("ai_generated", 0)),
        ai_edited=int(verdict_counts.get("ai_edited", 0)),
        likely_ai_generated=int(verdict_counts.get("likely_ai_generated", 0)),
        could_not_verify=int(verdict_counts.get("could_not_verify", 0)),
        no_markers_found=int(verdict_counts.get("no_markers_found", 0)),
        visible_watermarks=wm_count,
        c2pa_credentials=c2pa_count,
        cleanups_completed=int(cleanups_count),
    )

    file_types = [
        FileTypeCountSchema(format=fmt, count=cnt) for fmt, cnt in type_counter.most_common()
    ]
    daily_activity = [
        DailyActivitySchema(date=day, count=cnt) for day, cnt in sorted(day_counter.items())[-14:]
    ]

    recent_rows = (
        db.query(JobEvent, Job.filename)
        .join(Job, JobEvent.job_id == Job.id)
        .order_by(JobEvent.created_at.desc(), JobEvent.id.desc())
        .limit(10)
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

    return stats, file_types, daily_activity, recent_activity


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

    items = []
    for row in rows:
        wm_detected = False
        if row.watermark_json:
            with contextlib.suppress(json.JSONDecodeError):
                wm_detected = bool(json.loads(row.watermark_json).get("detected"))
        latest_out = row.outputs[-1].path if row.outputs else None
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
                output_filename=latest_out,
            )
        )

    stats, file_types, daily_activity, recent_activity = _compute_dashboard_aggregates(db)

    return HistoryResponseSchema(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        stats=stats,
        file_types=file_types,
        daily_activity=daily_activity,
        recent_activity=recent_activity,
    )


@router.get("/dashboard/stats", response_model=HistoryResponseSchema)
def get_dashboard_stats(
    db: Annotated[Session, Depends(get_db)],
) -> HistoryResponseSchema:
    return list_history(db=db, page=1, page_size=8)
