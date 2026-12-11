from datetime import timedelta

import httpx

from forge import worker
from forge.config import settings
from forge.db import Execution, now
from forge.workflows.registry import TEMPLATES

EMAIL = TEMPLATES["email"].example
FORM = TEMPLATES["form"].example
HEADER = {"X-Forge-Client": "dashboard"}


def submission(client, headers, workflow, data, **extra):
    response = client.post(
        f"/api/workflows/{workflow}/executions", headers=headers, json={"input": data, **extra}
    )
    assert response.status_code == 202, response.text
    return response.json()


def test_cookie_lifecycle_and_viewer_scope(client, bearer):
    assert client.get("/api/workflows").status_code == 401
    data = {"username": "viewer", "password": "example-long-passphrase"}
    assert client.post("/api/auth/session", json=data).status_code == 403
    login = client.post("/api/auth/session", json=data, headers=HEADER)
    assert login.status_code == 200 and "httponly" in login.headers["set-cookie"].lower()
    assert "samesite=strict" in login.headers["set-cookie"].lower()
    assert client.get("/api/workflows").status_code == 200
    assert client.delete("/api/auth/session").status_code == 403
    assert client.delete("/api/auth/session", headers=HEADER).status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    viewer = bearer("viewer")
    assert (
        client.post(
            "/api/workflows/email/executions", json={"input": EMAIL}, headers=viewer
        ).status_code
        == 403
    )
    assert client.get("/api/executions/id", headers=viewer).status_code == 403


def test_submit_snapshot_idempotency_and_stats(client, bearer):
    admin = bearer("admin")
    operator = bearer("operator")
    assert (
        client.put(
            "/api/workflows/email/config", json={"options": {}}, headers=operator
        ).status_code
        == 403
    )
    first = submission(client, operator, "email", EMAIL, idempotency_key="message-1")
    assert (
        client.put(
            "/api/workflows/email/config", json={"options": {"max_sentences": 1}}, headers=admin
        ).status_code
        == 200
    )
    assert (
        submission(client, operator, "email", EMAIL, idempotency_key="message-1")["id"]
        == first["id"]
    )
    conflict = client.post(
        "/api/workflows/email/executions",
        headers=operator,
        json={"input": EMAIL | {"subject": "Different"}, "idempotency_key": "message-1"},
    )
    assert conflict.status_code == 409
    worker.execute.run(first["id"])
    worker.execute.run(first["id"])
    result = client.get(f"/api/executions/{first['id']}", headers=operator).json()
    assert result["status"] == "succeeded" and result["attempts"] == 1
    assert result["options"]["max_sentences"] == 3 and result["result"]["category"] == "billing"
    stats = client.get("/api/stats", headers=operator).json()
    assert stats["counts"] == {"succeeded": 1}
    assert stats["usage"][0]["provider"] == "mock" and stats["usage"][0]["estimated_cost_usd"] == 0


def test_webhook_requires_approval_and_sends_at_most_once(client, bearer, monkeypatch):
    monkeypatch.setenv("FORGE_FORM_WEBHOOK_URL", "https://receiver.example/webhook")
    settings.cache_clear()
    operator, admin = bearer("operator"), bearer("admin")
    form = submission(client, operator, "form", FORM, options={"deliver_webhook": True})
    execution_id = form["id"]
    assert form["status"] == "awaiting_approval"
    deliveries = []

    def send(target, payload, event_id, http):
        deliveries.append((target, payload.copy(), event_id))
        return 204

    monkeypatch.setattr(worker.adapters, "send_form", send)
    worker.execute.run(execution_id)
    assert deliveries == []
    path = f"/api/executions/{execution_id}/approval"
    assert client.post(path, headers=operator, json={"confirm": True}).status_code == 403
    assert client.post(path, headers=admin, json={"confirm": False}).status_code == 400
    assert client.post(path, headers=admin, json={"confirm": True}).status_code == 200
    assert client.post(path, headers=admin, json={"confirm": True}).status_code == 409
    worker.execute.run(execution_id)
    worker.execute.run(execution_id)
    assert deliveries == [("https://receiver.example/webhook", FORM, execution_id)]
    data = client.get(f"/api/executions/{execution_id}", headers=admin).json()
    assert data["approved_by"] == "admin" and data["result"]["delivery_status"] == 204


def test_live_llm_cost_and_approval_binding(client, bearer, monkeypatch):
    monkeypatch.setenv("FORGE_PROVIDER", "ollama")
    monkeypatch.setenv("FORGE_LLM_MODEL", "fixture")
    monkeypatch.setenv("FORGE_INPUT_USD_PER_MILLION", "2")
    monkeypatch.setenv("FORGE_OUTPUT_USD_PER_MILLION", "4")
    settings.cache_clear()
    admin = bearer("admin")
    first = submission(client, admin, "email", EMAIL)
    path = f"/api/executions/{first['id']}"
    assert client.post(f"{path}/approval", headers=admin, json={"confirm": True}).status_code == 200
    http_client = httpx.Client
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "message": {"content": '{"summary":"Refund a duplicate payment."}'},
                "prompt_eval_count": 100,
                "eval_count": 50,
            },
        )
    )
    monkeypatch.setattr(
        worker.httpx, "Client", lambda **kwargs: http_client(transport=transport, **kwargs)
    )
    worker.execute.run(first["id"])
    detail = client.get(path, headers=admin).json()
    assert detail["result"]["summary"] == "Refund a duplicate payment."
    assert detail["estimated_cost_usd"] == 0.0004
    second = submission(client, admin, "email", EMAIL)
    path = f"/api/executions/{second['id']}"
    assert client.post(f"{path}/approval", headers=admin, json={"confirm": True}).status_code == 200
    monkeypatch.setenv("FORGE_LLM_MODEL", "changed")
    settings.cache_clear()
    worker.execute.run(second["id"])
    assert client.get(path, headers=admin).json()["error_code"] == "approval_changed"


def test_source_retries_and_persists_a_baseline(client, bearer, monkeypatch, store):
    from forge.errors import WorkflowError

    admin = bearer("admin")
    url = "https://example.com/"
    first = submission(client, admin, "website", {"url": url})
    boom = False

    def fetch(url, allowlist, http):
        if not boom:
            raise WorkflowError("source_unavailable", "Temporary failure.")
        return b"Current"

    monkeypatch.setattr(worker.adapters, "fetch", fetch)
    worker.execute.run(first["id"])
    worker.execute.run(first["id"])
    with store.begin() as db:
        row = db.get(Execution, first["id"])
        assert row and row.attempts == 1 and row.status == "queued"
        row.available_at = now() - timedelta(seconds=1)
    boom = True
    worker.execute.run(first["id"])
    second = submission(client, admin, "website", {"url": url})
    worker.execute.run(second["id"])
    assert (
        client.get(f"/api/executions/{first['id']}", headers=admin).json()["result"]["changed"]
        is None
    )
    assert (
        client.get(f"/api/executions/{second['id']}", headers=admin).json()["result"]["changed"]
        is False
    )


def test_recovers_an_expired_lease_without_replaying_webhook(client, bearer, store, monkeypatch):
    monkeypatch.setenv("FORGE_FORM_WEBHOOK_URL", "https://receiver.example/webhook")
    settings.cache_clear()
    admin = bearer("admin")
    result = submission(client, admin, "form", FORM, options={"deliver_webhook": True})
    path = f"/api/executions/{result['id']}"
    assert client.post(f"{path}/approval", headers=admin, json={"confirm": True}).status_code == 200
    claim = worker.claim_execution(result["id"], "claim-a")
    assert claim
    with store.begin() as db:
        row = db.get(Execution, result["id"])
        assert row
        row.available_at = now() - timedelta(seconds=1)
    worker.recover_expired()
    assert worker.claim_execution(result["id"], "claim-b") is None
    assert client.get(path, headers=admin).json()["error_code"] == "outcome_unknown"


def test_errors_are_sanitized_and_request_size_is_bounded(client, bearer):
    admin = bearer("admin")
    invalid = client.post("/api/auth/token", json={"username": "bad username", "password": "abcd"})
    assert invalid.status_code == 422 and "abcd" not in invalid.text
    response = client.post(
        "/api/workflows/form/executions", content=b"x" * 3_500_001, headers=admin
    )
    assert response.status_code == 413
    run = submission(client, admin, "form", {"form_id": "test", "fields": {"name": "example"}})
    worker.execute.run(run["id"])
    issues = client.get("/api/errors", headers=admin).json()
    assert issues[0]["error_code"] == "form_required" and "fields" not in issues[0]
