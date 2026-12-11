from datetime import timedelta

from forge.db import Execution, now
from forge.operations import queue_health, retention


def add_execution(db, status, created, finished=None):
    entry = Execution(
        workflow="email",
        status=status,
        requested_by="admin",
        fingerprint="fingerprint",
        payload={"message": "synthetic"},
        options={"example": True},
        result={"category": "billing"},
        approved_by="admin",
        created_at=created,
        available_at=created,
        finished_at=finished,
        error_code="fixture",
    )
    db.add(entry)
    db.flush()
    return entry.id


def test_retention_preview_preserves_data_and_confirmation_redacts_only_old_terminal_rows(store):
    current = now()
    oldest = current - timedelta(days=120)
    cutoff = current - timedelta(days=90)
    with store.begin() as db:
        redact_id = add_execution(db, "succeeded", oldest, oldest)
        queued_id = add_execution(db, "queued", oldest)
        recent_id = add_execution(db, "failed", oldest, current)
        assert retention(db, cutoff) == 1
    with store() as db:
        assert db.get_one(Execution, redact_id).payload == {"message": "synthetic"}
    with store.begin() as db:
        assert retention(db, cutoff, confirm=True) == 1
        assert retention(db, cutoff, confirm=True) == 0
    with store() as db:
        record = db.get_one(Execution, redact_id)
        assert (
            record.redacted_at and record.payload == record.options == {} and record.result is None
        )
        assert record.status == "succeeded" and record.approved_by == "admin"
        assert record.fingerprint == "fingerprint" and record.error_code == "fixture"
        for preserved in (queued_id, recent_id):
            assert db.get_one(Execution, preserved).redacted_at is None


def test_queue_age_excludes_approvals_and_delayed_retries(store):
    current = now()
    with store.begin() as db:
        add_execution(db, "queued", current - timedelta(seconds=63))
        add_execution(db, "queued", current + timedelta(seconds=10))
        add_execution(db, "awaiting_approval", current - timedelta(days=1))
        add_execution(db, "running", current - timedelta(seconds=5))
        assert queue_health(db, current, 60) == {
            "ready": 1,
            "oldest_ready_seconds": 63,
            "expired_leases": 1,
            "threshold_seconds": 60,
            "alert": True,
        }


def test_queue_endpoint_requires_authentication(client, bearer):
    assert client.get("/api/ops/queue").status_code == 401
    response = client.get("/api/ops/queue", headers=bearer("viewer"))
    assert response.status_code == 200
    assert response.json()["ready"] == 0 and response.json()["alert"] is False
