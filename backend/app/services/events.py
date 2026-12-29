from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.db import JobEvent
from app.models.schemas import EventLevel


def append_job_event(
    db: Session,
    job_id: str,
    level: EventLevel,
    step: str,
    message: str,
    progress: int,
) -> JobEvent:
    max_seq = db.query(func.max(JobEvent.seq)).filter(JobEvent.job_id == job_id).scalar() or 0
    event = JobEvent(
        job_id=job_id,
        seq=max_seq + 1,
        level=level,
        step=step,
        message=message,
        progress=max(0, min(100, progress)),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event
