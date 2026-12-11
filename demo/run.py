"""Run the synthetic Automation Forge demo through the public API. Standard library only.

It submits nine offline jobs, checks their results, and sends nothing outside the stack.
"""

import base64
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

URL = os.getenv("FORGE_URL", "http://127.0.0.1:8080").rstrip("/")
SCAN = Path(__file__).parents[1] / "tests/fixtures/scanned-invoice.pdf"
# Workflow, result field and expected value for the bundled synthetic examples.
CHECKS = [
    ("email", "category", "billing"),
    ("ticket", "priority", "high"),
    ("invoice", "total", "USD 120.00"),
    ("report", "row_count", 2),
    ("lead", "score", 100),
    ("form", "form_id", "contact"),
    ("meeting", "decisions", ["We decided to ship."]),
    ("document", "missing", []),
]


def call(method, path, token=None, body=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(URL + path, data, headers, method=method)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310
            content = response.read()
            return json.loads(content) if content else None
    except urllib.error.HTTPError as error:
        sys.exit(f"{method} {path} returned HTTP {error.code}: {error.read().decode()[:200]}")
    except urllib.error.URLError as error:
        sys.exit(f"Cannot reach {URL}: {error.reason}. Start the stack or set FORGE_URL.")


def run(token, workflow, data, key):
    path = f"/api/workflows/{workflow}/executions"
    job = call("POST", path, token, {"input": data, "idempotency_key": key})
    deadline = time.monotonic() + 60
    while job["status"] in {"queued", "running"} and time.monotonic() < deadline:
        time.sleep(1)
        job = call("GET", f"/api/executions/{job['id']}", token)
    if job["status"] == "awaiting_approval":
        sys.exit("A live provider is configured. Set FORGE_PROVIDER=mock to run the offline demo.")
    return job


def main():
    user = os.getenv("FORGE_DEMO_USER", "admin")
    password = os.getenv("FORGE_DEMO_PASSWORD") or getpass.getpass(f"Password for {user}: ")
    credentials = {"username": user, "password": password}
    token = call("POST", "/api/auth/token", body=credentials)["access_token"]
    examples = {item["slug"]: item["example"] for item in call("GET", "/api/workflows", token)}
    scan = {"pdf_base64": base64.b64encode(SCAN.read_bytes()).decode()}
    jobs = [(slug, examples[slug], field, value) for slug, field, value in CHECKS]
    jobs.append(("invoice", scan, "invoice_number", "INV-204"))
    failures = 0
    for workflow, data, field, expected in jobs:
        key = f"demo-{uuid.uuid4()}"
        job = run(token, workflow, data, key)
        actual = (job.get("result") or {}).get(field)
        passed = job["status"] == "succeeded" and actual == expected
        failures += not passed
        label = "scanned invoice (OCR)" if data is scan else workflow
        print(f"{'ok  ' if passed else 'FAIL'} {label:22} {field} = {actual!r}")
        if workflow == "email":
            replay = run(token, workflow, data, key)
            failures += replay["id"] != job["id"]
            print(
                f"     replay with the same idempotency key: same job = {replay['id'] == job['id']}"
            )
    call("DELETE", "/api/auth/session", token)
    print(f"{len(jobs) - failures}/{len(jobs)} passed" if not failures else f"{failures} failed")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
