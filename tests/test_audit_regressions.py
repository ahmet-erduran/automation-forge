"""Regression tests for defects confirmed in the v0.1.0 audit. See AUDIT_REPORT.md."""

import io
import logging
import time
import zipfile
from base64 import b64encode

import httpx
import pytest
from celery.exceptions import SoftTimeLimitExceeded
from openpyxl import Workbook
from sqlalchemy import text as sql
from sqlalchemy.exc import SQLAlchemyError

from forge import db, worker
from forge.config import Settings, settings
from forge.errors import WorkflowError
from forge.logging import configure_logging
from forge.workflows import files, sources
from forge.workflows.registry import TEMPLATES, Context, run

HOOK_URL = "https://receiver.example/hooks/capability-secret"


def submit(client, headers, workflow, data, **extra):
    response = client.post(
        f"/api/workflows/{workflow}/executions", headers=headers, json={"input": data, **extra}
    )
    assert response.status_code == 202, response.text
    return response.json()["id"]


# H1 — crafted invoice text must not stall a worker


@pytest.mark.parametrize("label", ["Total", "Invoice No", "Date", "Vendor"])
def test_invoice_fields_are_matched_in_linear_time(label):
    started = time.perf_counter()
    files.invoice_fields(f"{label}{' ' * 29_000}x")
    assert time.perf_counter() - started < 2


@pytest.mark.parametrize(
    ("workflow", "options", "code"),
    [("email", None, "time_limit"), ("form", {"deliver_webhook": True}, "outcome_unknown")],
)
def test_time_limit_fails_the_job_without_a_retry(
    client, bearer, monkeypatch, workflow, options, code
):
    monkeypatch.setenv("FORGE_FORM_WEBHOOK_URL", HOOK_URL)
    settings.cache_clear()
    admin = bearer("admin")
    execution = submit(client, admin, workflow, TEMPLATES[workflow].example, options=options)
    path = f"/api/executions/{execution}"
    if options:
        client.post(f"{path}/approval", headers=admin, json={"confirm": True}).raise_for_status()

    def interrupt(*args):
        raise SoftTimeLimitExceeded

    monkeypatch.setattr(worker, "run", interrupt)
    worker.execute.run(execution)
    detail = client.get(path, headers=admin).json()
    assert (detail["status"], detail["error_code"]) == ("failed", code)
    assert worker.celery.conf.task_soft_time_limit < worker.celery.conf.task_time_limit


# H2 — invoice totals must not be taken from a tax line


@pytest.mark.parametrize(
    ("content", "total"),
    [
        ("Total Tax 20.00\nTotal: 120.00", "120.00"),
        ("Total VAT 20.00\nGrand Total USD 120.00", "USD 120.00"),
        ("Toplam KDV 20,00\nGenel Toplam: 1.234,56 TL", "1.234,56 TL"),
        ("Total: 120.00\nThank you", "120.00"),
        ("Total Due: $120.00", "$120.00"),
        ("Total:\n€ 99.50", "€ 99.50"),
        ("Total Tax 20.00", None),
        ("Total: n/a", None),
    ],
)
def test_invoice_total_ignores_tax_lines_and_following_text(content, total):
    assert files.invoice_fields(content)["total"] == total


# H3 — website monitoring must see changes on valid HTML


def digest(html, **options):
    data = sources.WebsiteInput(url="https://source.example/")
    return sources.website(data, sources.WebsiteConfig(**options), html)["sha256"]


@pytest.mark.parametrize(
    "page",
    [
        b"<!doctype html><html><head><title>t</title><body><p>%s</p>",
        b"<!doctype html><html><head><meta charset=utf-8><title>t</title><p>%s",
        b"<html><head><title>t</title></head><body>%s</body></html>",
    ],
)
def test_website_detects_changes_when_optional_head_tags_are_omitted(page):
    assert digest(page % b"price 10") != digest(page % b"price 99")
    ignored = page.replace(b"<title>t", b"<title>other")
    assert digest(page % b"price 10") == digest(ignored % b"price 10")


def test_website_without_visible_text_is_an_error_instead_of_unchanged():
    shell = b'<html><head></head><body><div id="root"></div><script>x()</script></body></html>'
    with pytest.raises(WorkflowError) as error:
        digest(shell)
    assert error.value.code == "source_no_text"
    assert digest(shell, visible_text=False)


# H4 — spreadsheets must not be silently truncated


def workbook(*rows):
    target = io.BytesIO()
    book = Workbook()
    for row in rows:
        book.active.append(row)
    book.save(target)
    return target.getvalue()


def with_dimension(payload, reference):
    target = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(payload)) as old, zipfile.ZipFile(target, "w") as new:
        for name in old.namelist():
            content = old.read(name)
            if name.endswith("sheet1.xml"):
                assert b'ref="A1:B4"' in content
                content = content.replace(b'ref="A1:B4"', f'ref="{reference}"'.encode())
            new.writestr(name, content)
    return target.getvalue()


def excel(payload):
    return files.report(
        files.ReportInput(format="xlsx", xlsx_base64=b64encode(payload).decode()),
        files.ReportConfig(numeric_columns=["revenue"]),
    )


@pytest.mark.parametrize("reference", ["A1", "A1:B2", "A1:B4"])
def test_excel_report_does_not_trust_the_declared_dimension(reference):
    payload = workbook(["team", "revenue"], ["N", 10], ["S", 20], ["W", 30])
    result = excel(with_dimension(payload, reference))
    assert result["row_count"] == 3 and result["numeric"]["revenue"]["sum"] == 60


def test_excel_report_ignores_blank_rows_and_keeps_short_rows():
    result = excel(workbook(["team", "revenue", "note"], ["N", 10], [None, None, None], ["S", 5]))
    assert result["row_count"] == 2 and result["numeric"]["revenue"]["sum"] == 15
    with pytest.raises(WorkflowError) as error:
        excel(workbook(["team", "revenue"], ["N", 10, "outside the header"]))
    assert error.value.code == "report_rows"


# H5 — provider output must be used, or visibly reported as unused


def complete(workflow, reply):
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": reply}],
                "usage": {"input_tokens": 9, "output_tokens": 4},
            },
        )

    config = Settings(_env_file=None, provider="anthropic", llm_model="m", llm_api_key="fixture")
    template = TEMPLATES[workflow]
    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        result, completion = run(
            workflow, template.example, template.defaults, Context(config, http)
        )
    return result, completion, requests[0].content.decode()


def test_fenced_provider_json_is_used_and_prompt_names_the_fields():
    result, completion, prompt = complete("email", '```json\n{"summary": "Model text"}\n```')
    assert result["summary"] == "Model text" and completion.applied
    assert '\\"summary\\"' in prompt.split('"messages"')[0]


@pytest.mark.parametrize(
    ("workflow", "reply", "applied"),
    [
        ("email", '{"summary": "cut o', False),
        ("ticket", '{"ticket_summary": "unknown key"}', False),
        ("document", '{"Account": "flat"}', False),
        ("document", '{"fields": {"Account": null}}', True),
        ("invoice", '{"invoice_number": null}', True),
        ("meeting", '{"decisions": []}', True),
    ],
)
def test_unusable_provider_output_is_flagged(workflow, reply, applied):
    _, completion, _ = complete(workflow, reply)
    assert completion.applied is applied and completion.output_tokens == 4


def test_ignored_provider_output_is_visible_on_the_execution(client, bearer, monkeypatch):
    monkeypatch.setenv("FORGE_PROVIDER", "ollama")
    monkeypatch.setenv("FORGE_LLM_MODEL", "fixture")
    settings.cache_clear()
    admin = bearer("admin")
    execution = submit(client, admin, "email", TEMPLATES["email"].example)
    path = f"/api/executions/{execution}"
    client.post(f"{path}/approval", headers=admin, json={"confirm": True}).raise_for_status()
    original = httpx.Client
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"message": {"content": "Sorry, no."}})
    )
    monkeypatch.setattr(
        worker.httpx, "Client", lambda **options: original(transport=transport, **options)
    )
    worker.execute.run(execution)
    detail = client.get(path, headers=admin).json()
    assert (detail["status"], detail["error_code"]) == ("succeeded", "llm_ignored")
    assert detail["result"]["category"] == "billing"


# H6 — webhook capability URLs and record contents must stay out of summaries and logs


def test_viewer_summaries_do_not_expose_the_webhook_destination(client, bearer, monkeypatch):
    monkeypatch.setenv("FORGE_FORM_WEBHOOK_URL", HOOK_URL)
    settings.cache_clear()
    execution = submit(
        client,
        bearer("operator"),
        "form",
        TEMPLATES["form"].example,
        options={"deliver_webhook": True},
    )
    listing = client.get("/api/executions", headers=bearer("viewer"))
    assert execution in listing.text and "capability-secret" not in listing.text
    detail = client.get(f"/api/executions/{execution}", headers=bearer("admin")).json()
    assert detail["approval"]["destination"] == HOOK_URL


def test_request_urls_are_not_logged_at_the_worker_log_level(caplog):
    configure_logging()
    with caplog.at_level(logging.INFO):
        with httpx.Client(
            transport=httpx.MockTransport(lambda request: httpx.Response(204))
        ) as client:
            client.post(HOOK_URL)
    assert "capability-secret" not in caplog.text


def test_database_errors_hide_record_contents():
    with db.engine.connect() as connection, pytest.raises(SQLAlchemyError) as error:
        connection.execute(sql("SELECT :value FROM missing_table"), {"value": "private-record"})
    assert "private-record" not in str(error.value)


# M1 — ordinary email subjects exceed 80 characters


@pytest.mark.parametrize(("workflow", "field"), [("email", "subject"), ("ticket", "title")])
def test_long_subjects_are_accepted(client, bearer, workflow, field):
    payload = TEMPLATES[workflow].example | {field: "Re: " + "x" * 200}
    submit(client, bearer("operator"), workflow, payload)
