import logging
from datetime import UTC, datetime

from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.orm import Session

from forge.db import Execution

logger = logging.getLogger("forge.ops")


def queue_health(db: Session, current: datetime, threshold: int) -> dict[str, bool | int]:
    ready, oldest = db.execute(
        select(func.count(), func.min(Execution.available_at)).where(
            Execution.status == "queued", Execution.available_at <= current
        )
    ).one()
    age = (
        max(0, int((current - oldest.replace(tzinfo=oldest.tzinfo or UTC)).total_seconds()))
        if oldest
        else 0
    )
    expired = (
        db.scalar(
            select(func.count())
            .select_from(Execution)
            .where(Execution.status == "running", Execution.available_at <= current)
        )
        or 0
    )
    return {
        "ready": ready,
        "oldest_ready_seconds": age,
        "expired_leases": expired,
        "threshold_seconds": threshold,
        "alert": age >= threshold or expired > 0,
    }


def retention(db: Session, before: datetime, *, confirm: bool = False) -> int:
    eligible = (
        Execution.status.in_(("succeeded", "failed")),
        Execution.redacted_at.is_(None),
        Execution.finished_at < before,
    )
    if not confirm:
        return db.scalar(select(func.count()).select_from(Execution).where(*eligible)) or 0
    updated: CursorResult = db.connection().execute(
        update(Execution)
        .where(*eligible)
        .values(payload={}, options={}, result=None, redacted_at=func.now())
    )
    return updated.rowcount
