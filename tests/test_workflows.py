from base64 import b64encode
from io import BytesIO

import httpx
import pytest
from openpyxl import Workbook

from forge.config import Settings
from forge.errors import WorkflowError
from forge.workflows.registry import TEMPLATES, Context, run

WEB = "https://example.com/"
RSS = "https://www.w3.org/news/feed/"
ATOM = "https://example.org/feed"
RSS_BODY = b"<rss><channel><item><title>Forge update</title><link>https://example.org/1</link></item></channel></rss>"
ATOM_BODY = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Forge update</title><link href="https://example.org/1"/></entry></feed>'


@pytest.fixture
def execute():
    sources = {
        WEB: b"<html><head><title>Hidden</title></head><body>Content!</body></html>",
        RSS: RSS_BODY,
        ATOM: ATOM_BODY,
    }
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=sources[str(request.url)])
    )
    with httpx.Client(transport=transport) as client:
        config = Settings(_env_file=None, provider="mock", fetch_urls=list(sources))

        def perform(slug, data=None, config_overrides=None):
            template = TEMPLATES[slug]
            return run(
                slug,
                template.example if data is None else data,
                template.defaults | (config_overrides or {}),
                Context(config, client),
            )

        yield perform


@pytest.mark.parametrize(
    ("slug", "expected"),
    [
        ("email", {"category": "billing", "summary": "I paid twice. Can you refund one payment?"}),
        (
            "invoice",
            {
                "invoice_number": "INV-42",
                "invoice_date": "2026-01-12",
                "vendor": "Example Co",
                "total": "USD 120.00",
            },
        ),
        (
            "ticket",
            {
                "category": "support",
                "priority": "high",
                "summary": "The checkout service is broken.",
            },
        ),
        (
            "report",
            {
                "row_count": 2,
                "numeric": {"revenue": {"count": 2, "sum": 205.0, "min": 85.0, "max": 120.0}},
            },
        ),
        ("website", {"changed": None, "url": WEB}),
        (
            "feeds",
            {
                "unique_items": 1,
                "items": [
                    {
                        "title": "Forge update",
                        "link": "https://example.org/1",
                        "source": RSS,
                        "published": "",
                    }
                ],
            },
        ),
        ("form", {"form_id": "contact", "fields": {"email": "reader@example.com"}}),
        ("lead", {"company": "Example Co", "score": 100, "qualified": True}),
        (
            "meeting",
            {
                "decisions": ["We decided to ship."],
                "action_items": ["Action: Pat will write notes."],
            },
        ),
        ("document", {"fields": {"Account": "Example Co", "Reference": "A-42"}, "missing": []}),
    ],
)
def test_template_examples(execute, slug, expected):
    result, usage = execute(slug)
    assert result | expected == result
    if TEMPLATES[slug].instruction:
        assert usage and usage.input_tokens == usage.output_tokens == 0
    else:
        assert usage is None


@pytest.mark.parametrize("slug", sorted(TEMPLATES))
def test_all_input_contracts_reject_unknown_fields(execute, slug):
    with pytest.raises(WorkflowError, match="unknown_field"):
        execute(slug, TEMPLATES[slug].example | {"unknown_field": 1})


def test_excel_report(execute):
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Sales"
    sheet.append(["team", "revenue"])
    sheet.append(["North", 3])
    sheet.append(["South", 7])
    target = BytesIO()
    workbook.save(target)
    result, _ = execute(
        "report",
        {"format": "xlsx", "xlsx_base64": b64encode(target.getvalue()).decode()},
        {"sheet": "Sales"},
    )
    assert result["numeric"]["revenue"] == {"count": 2, "sum": 10, "min": 3, "max": 7}


def test_website_digest_and_feed_deduplication(execute):
    baseline, _ = execute("website")
    match, _ = execute("website", {"url": WEB, "previous_sha256": baseline["sha256"]})
    change, _ = execute("website", {"url": WEB, "previous_sha256": "0" * 64})
    feeds, _ = execute("feeds", {"urls": [RSS, ATOM]}, {"contains": "forge"})
    assert not match["changed"] and change["changed"]
    assert feeds["unique_items"] == 1


@pytest.mark.parametrize(
    ("slug", "payload", "options", "code"),
    [
        ("invoice", {"pdf_base64": "????"}, {}, "file_encoding"),
        ("report", {"format": "csv", "csv_text": "team,revenue\nX,nan"}, {}, "report_numeric"),
        ("form", {"form_id": "x", "fields": {"email": " "}}, {}, "form_required"),
        ("website", {"url": "https://127.0.0.1/"}, {}, "source_denied"),
        ("email", {"subject": "invoice", "body": "hello"}, {"categories": {}}, "validation"),
    ],
)
def test_known_workflow_errors(execute, slug, payload, options, code):
    with pytest.raises(WorkflowError) as error:
        execute(slug, payload, options)
    assert error.value.code == code
