import os
import ssl
import time
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from forge.workflows.registry import TEMPLATES

pytestmark = pytest.mark.services


@pytest.fixture(scope="module")
def service():
    if not os.getenv("FORGE_TEST_URL"):
        pytest.skip("Set FORGE_TEST_URL to a running isolated Compose stack.")
    password = os.environ["FORGE_TEST_PASSWORD"]
    trust = ssl.create_default_context()
    if ca := os.getenv("FORGE_TEST_CA_FILE"):
        trust.load_verify_locations(cafile=ca)
    with httpx.Client(
        base_url=os.environ["FORGE_TEST_URL"], timeout=10, trust_env=False, verify=trust
    ) as client:
        tokens = {}
        for role in ("admin", "operator", "viewer"):
            login = client.post("/api/auth/token", json={"username": role, "password": password})
            assert login.is_success, login.text
            tokens[role] = {"Authorization": "Bearer " + login.json()["access_token"]}
        yield client, tokens


def wait_for(client, headers, execution_ids):
    expires = time.monotonic() + 45
    pending, output = set(execution_ids), {}
    while pending and time.monotonic() < expires:
        for execution_id in tuple(pending):
            response = client.get(f"/api/executions/{execution_id}", headers=headers)
            response.raise_for_status()
            record = response.json()
            if record["status"] in {"succeeded", "failed"}:
                output[execution_id] = record
                pending.remove(execution_id)
        if pending:
            time.sleep(0.5)
    assert not pending, f"Executions still pending: {pending}"
    return output


def test_full_stack_health_and_built_dashboard(service):
    client, _ = service
    assert client.get("/api/health/ready").json() == {"status": "ok"}
    spec = client.get("/openapi.json")
    assert spec.is_success and spec.json()["info"]["title"] == "Automation Forge"
    page = client.get("/")
    assert page.is_success and "<title>Automation Forge</title>" in page.text
    assert "frame-ancestors 'none'" in page.headers["Content-Security-Policy"]


def test_concurrent_idempotency_and_roles(service):
    client, tokens = service
    endpoint = "/api/workflows/email/executions"
    body = {"input": TEMPLATES["email"].example, "idempotency_key": str(uuid4())}
    assert client.post(endpoint, json=body, headers=tokens["viewer"]).status_code == 403
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(
            pool.map(
                lambda _: client.post(endpoint, json=body, headers=tokens["operator"]), range(6)
            )
        )
    assert all(response.status_code == 202 for response in responses)
    ids = {response.json()["id"] for response in responses}
    assert len(ids) == 1
    result = wait_for(client, tokens["operator"], ids)[ids.pop()]
    assert result["status"] == "succeeded" and result["attempts"] == 1


def test_scanned_invoice_through_worker(service):
    client, tokens = service
    scan = Path(__file__).parent / "fixtures/scanned-invoice.pdf"
    response = client.post(
        "/api/workflows/invoice/executions",
        json={"input": {"pdf_base64": b64encode(scan.read_bytes()).decode()}},
        headers=tokens["operator"],
    )
    assert response.status_code == 202
    execution_id = response.json()["id"]
    result = wait_for(client, tokens["operator"], [execution_id])[execution_id]
    assert result["status"] == "succeeded", result
    assert result["result"]["invoice_number"] == "INV-204"
    assert result["result"]["vendor"] == "Cedar Supply"


def test_eight_local_workflows_and_failure_through_worker(service):
    client, tokens = service
    operator = tokens["operator"]
    execution_ids = {}
    for slug, template in TEMPLATES.items():
        if slug in {"website", "feeds"}:
            continue
        response = client.post(
            f"/api/workflows/{slug}/executions", json={"input": template.example}, headers=operator
        )
        assert response.status_code == 202, response.text
        execution_ids[response.json()["id"]] = slug
    failed = client.post(
        "/api/workflows/invoice/executions",
        json={"input": {"pdf_base64": "????"}},
        headers=operator,
    )
    assert failed.status_code == 202
    bad_id = failed.json()["id"]
    records = wait_for(client, operator, [*execution_ids, bad_id])
    assert all(records[key]["status"] == "succeeded" for key in execution_ids), records
    assert records[bad_id]["error_code"] == "file_encoding"
    assert client.get("/api/stats", headers=operator).json()["counts"]["succeeded"] >= 8
    assert bad_id in {entry["id"] for entry in client.get("/api/errors", headers=operator).json()}


def test_external_delivery_waits_for_admin(service):
    client, tokens = service
    response = client.post(
        "/api/workflows/form/executions",
        json={"input": TEMPLATES["form"].example, "options": {"deliver_webhook": True}},
        headers=tokens["operator"],
    )
    assert response.status_code == 202, response.text
    result = response.json()
    assert result["status"] == "awaiting_approval" and result["attempts"] == 0
    path = f"/api/executions/{result['id']}/approval"
    assert client.post(path, json={"confirm": True}, headers=tokens["operator"]).status_code == 403
    assert client.post(path, json={"confirm": False}, headers=tokens["admin"]).status_code == 400
    detail = client.get(f"/api/executions/{result['id']}", headers=tokens["admin"]).json()
    assert detail["status"] == "awaiting_approval" and detail["approved_by"] is None
