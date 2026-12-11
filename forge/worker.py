import hashlib
import logging
import ssl
from datetime import timedelta
from typing import Any

import httpx
from celery import Celery
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from forge import adapters
from forge.config import settings
from forge.db import Execution, Sessions, WebsiteSnapshot, new_id, now
from forge.errors import WorkflowError
from forge.logging import configure_logging
from forge.workflows.registry import TEMPLATES, Context, approval_plan, run

logger = logging.getLogger("forge.worker")
celery = Celery("forge", broker=settings().redis_url)
celery.conf.update(
    task_ignore_result=True,
    task_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 600, "socket_timeout": 5},
    # The soft limit fails a job cleanly. The hard limit covers code that cannot be interrupted.
    task_soft_time_limit=120,
    task_time_limit=150,
    timezone="UTC",
    beat_schedule={"dispatch-ready-executions": {"task": "forge.dispatch", "schedule": 5.0}},
)
LEASE_SECONDS = 210
MAX_ATTEMPTS = 3
configure_logging()


def recover_expired() -> None:
    current = now()
    with Sessions.begin() as db:
        expired = list(
            db.scalars(
                select(Execution)
                .where(Execution.status == "running", Execution.available_at <= current)
                .limit(100)
            )
        )
        for record in expired:
            retry = not record.approval and record.attempts < MAX_ATTEMPTS
            db.execute(
                update(Execution)
                .where(
                    Execution.id == record.id,
                    Execution.status == "running",
                    Execution.claim == record.claim,
                )
                .values(
                    status="queued" if retry else "failed",
                    claim=None,
                    available_at=current,
                    publish_after=None,
                    finished_at=None if retry else current,
                    error_code="outcome_unknown" if record.approval else "worker_lost",
                    error="Execution exceeded its worker lease.",
                )
            )


@celery.task(name="forge.dispatch")
def dispatch() -> None:
    recover_expired()
    with Sessions() as db:
        ready = list(
            db.scalars(
                select(Execution.id)
                .where(
                    Execution.status == "queued",
                    Execution.available_at <= now(),
                    or_(Execution.publish_after.is_(None), Execution.publish_after <= now()),
                )
                .order_by(Execution.available_at, Execution.id)
                .limit(100)
            )
        )
    for execution_id in ready:
        # Throttle repeat publications while preserving recoverability if publishing fails.
        with Sessions.begin() as db:
            reserved = db.execute(
                update(Execution)
                .where(
                    Execution.id == execution_id,
                    Execution.status == "queued",
                    Execution.available_at <= now(),
                    or_(Execution.publish_after.is_(None), Execution.publish_after <= now()),
                )
                .values(publish_after=now() + timedelta(seconds=30))
                .returning(Execution.id)
            ).scalar_one_or_none()
        if reserved:
            execute.delay(execution_id)


def claim_execution(execution_id: str, claim: str) -> Execution | None:
    current = now()
    with Sessions.begin() as db:
        # A stale delivery cannot bypass a retry delay.
        return db.scalars(
            update(Execution)
            .where(
                Execution.id == execution_id,
                Execution.status == "queued",
                Execution.available_at <= current,
            )
            .values(
                status="running",
                claim=claim,
                publish_after=None,
                attempts=Execution.attempts + 1,
                started_at=current,
                available_at=current + timedelta(seconds=LEASE_SECONDS),
            )
            .returning(Execution)
        ).one_or_none()


def save_website_snapshot(db: Session, execution: Execution, result: dict[str, Any]) -> None:
    key = hashlib.sha256(
        f"{execution.options['visible_text']}:{result['url']}".encode()
    ).hexdigest()
    previous = execution.payload.get("previous_sha256")
    current = result["sha256"]
    query = select(WebsiteSnapshot).where(WebsiteSnapshot.source_key == key).with_for_update()
    snapshot = db.scalar(query)
    if snapshot is None:
        try:
            with db.begin_nested():
                db.add(WebsiteSnapshot(source_key=key, digest=current))
        except IntegrityError:
            snapshot = db.scalars(query).one()
    if snapshot is not None:
        previous = previous or snapshot.digest
        snapshot.digest = current
    result["changed"] = current != previous if previous else None


@celery.task(name="forge.execute")
def execute(execution_id: str) -> None:
    claim = new_id()
    record = claim_execution(execution_id, claim)
    if record is None:
        return
    config = settings()
    fields: dict[str, Any] = {"status": "succeeded", "error": None, "error_code": None}
    try:
        plan = approval_plan(TEMPLATES[record.workflow], record.workflow, record.options, config)
        if record.approval != plan or (plan and not record.approved_by):
            raise WorkflowError(
                "approval_changed", "The approved action or destination has changed."
            )
        trust = ssl.create_default_context()
        if config.worker_ca_file:
            trust.load_verify_locations(cafile=config.worker_ca_file)
        with httpx.Client(trust_env=False, follow_redirects=False, verify=trust) as client:
            result, completion = run(
                record.workflow, record.payload, record.options, Context(config, client)
            )
            if plan and plan["kind"] == "webhook":
                result["delivery_status"] = adapters.send_form(
                    plan["destination"], result, execution_id, client
                )
        fields["result"] = result
        if completion is not None:
            fields.update(
                provider=config.provider,
                input_tokens=completion.input_tokens,
                output_tokens=completion.output_tokens,
                estimated_cost_usd=(
                    completion.input_tokens * config.input_usd_per_million
                    + completion.output_tokens * config.output_usd_per_million
                )
                / 1_000_000,
            )
            if not completion.applied:
                fields.update(
                    error_code="llm_ignored",
                    error="The provider response had no usable fields. The local result was kept.",
                )
    except WorkflowError as exc:
        fields.update(status="failed", error=str(exc), error_code=exc.code)
        if exc.code == "source_unavailable" and record.attempts < MAX_ATTEMPTS:
            fields.update(
                status="queued", available_at=now() + timedelta(seconds=5 * 2**record.attempts)
            )
    except SoftTimeLimitExceeded:
        fields.update(
            status="failed",
            error="Execution exceeded its processing time limit.",
            error_code="outcome_unknown" if record.approval else "time_limit",
        )
    except Exception as exc:
        logger.error("Workflow raised %s", type(exc).__name__, extra={"execution_id": execution_id})
        fields.update(
            status="failed", error="An internal execution error occurred.", error_code="internal"
        )
    fields.update(claim=None, finished_at=None if fields["status"] == "queued" else now())
    with Sessions.begin() as db:
        statement = update(Execution).where(
            Execution.id == execution_id,
            Execution.status == "running",
            Execution.claim == claim,
        )
        # Fence stale workers before updating the baseline in the same transaction.
        saved = db.execute(statement.values(**fields).returning(Execution.id)).scalar_one_or_none()
        if saved and record.workflow == "website" and "result" in fields:
            save_website_snapshot(db, record, fields["result"])
            db.execute(
                update(Execution)
                .where(Execution.id == execution_id)
                .values(result=fields["result"])
            )
    if saved:
        logger.info(
            "Execution updated",
            extra={
                "execution_id": execution_id,
                "workflow": record.workflow,
                "status": fields["status"],
                "error_code": fields.get("error_code"),
            },
        )
