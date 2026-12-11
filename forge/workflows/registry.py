from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from forge import adapters
from forge.config import GEMINI_API_BASE, Settings
from forge.errors import WorkflowError
from forge.llm import Completion, HttpProvider, MockProvider, Provider
from forge.workflows import files, sources, text


@dataclass(frozen=True)
class Context:
    config: Settings
    client: httpx.Client


@dataclass(frozen=True)
class Template:
    title: str
    input_schema: type[BaseModel]
    config_schema: type[BaseModel]
    process: Callable[[Any, Any, Context], tuple[dict[str, Any], dict[str, Any]]]
    example: dict[str, Any]
    defaults: dict[str, Any]
    instruction: str = ""


def pure(
    fn: Callable[..., dict[str, Any]],
) -> Callable[[Any, Any, Context], tuple[dict[str, Any], dict[str, Any]]]:
    def run(
        data: BaseModel, config: BaseModel, context: Context
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        return fn(data, config), data.model_dump(mode="json")

    return run


def invoice(
    data: files.InvoiceInput, config: files.InvoiceConfig, context: Context
) -> tuple[dict[str, Any], dict[str, Any]]:
    result, extracted = files.invoice(data, config)
    return result, {"text": extracted}


def website(
    data: sources.WebsiteInput, config: sources.WebsiteConfig, context: Context
) -> tuple[dict[str, Any], dict[str, Any]]:
    payload = adapters.fetch(str(data.url), context.config.fetch_urls, context.client)
    return sources.website(data, config, payload), {}


def feeds(
    data: sources.FeedInput, config: sources.FeedConfig, context: Context
) -> tuple[dict[str, Any], dict[str, Any]]:
    content = [
        (str(url), adapters.fetch(str(url), context.config.fetch_urls, context.client))
        for url in data.urls
    ]
    return sources.aggregate_feeds(content, config), {}


from forge.workflows.examples import INVOICE_BASE64  # noqa: E402

TEMPLATES = {
    "email": Template(
        "Email classification",
        text.EmailInput,
        text.EmailConfig,
        pure(text.email),
        {"subject": "Refund request", "body": "I paid twice. Can you refund one payment?"},
        {},
        'Summarize the email in options.max_sentences sentences. Use the shape {"summary": string}.',
    ),
    "invoice": Template(
        "PDF invoice extraction",
        files.InvoiceInput,
        files.InvoiceConfig,
        invoice,
        {"pdf_base64": INVOICE_BASE64},
        {},
        "Extract invoice_number, invoice_date, total and vendor. Use null for unknown fields.",
    ),
    "ticket": Template(
        "Support ticket classification",
        text.TicketInput,
        text.TicketConfig,
        pure(text.ticket),
        {"title": "Production outage", "description": "The checkout service is broken."},
        {},
        'Summarize the ticket in options.max_sentences sentences. Use the shape {"summary": string}.',
    ),
    "report": Template(
        "Excel and CSV report",
        files.ReportInput,
        files.ReportConfig,
        pure(files.report),
        {"format": "csv", "csv_text": "team,revenue\nNorth,120\nSouth,85\n"},
        {"numeric_columns": ["revenue"]},
    ),
    "website": Template(
        "Website change monitoring",
        sources.WebsiteInput,
        sources.WebsiteConfig,
        website,
        {"url": "https://example.com/"},
        {},
    ),
    "feeds": Template(
        "RSS and news aggregation",
        sources.FeedInput,
        sources.FeedConfig,
        feeds,
        {"urls": ["https://www.w3.org/news/feed/"]},
        {},
    ),
    "form": Template(
        "Form submission processing",
        text.FormInput,
        text.FormConfig,
        pure(text.form),
        {"form_id": "contact", "fields": {"email": "reader@example.com"}},
        {},
    ),
    "lead": Template(
        "CRM lead qualification",
        text.LeadInput,
        text.LeadConfig,
        pure(text.lead),
        {
            "company": "Example Co",
            "employee_count": 25,
            "budget_usd": 10000,
            "industry": "software",
            "need": "Automate handoffs from intake to billing",
        },
        {},
    ),
    "meeting": Template(
        "Meeting transcript summarization",
        text.TextInput,
        text.SummaryConfig,
        pure(text.meeting),
        {"text": "We decided to ship.\nAction: Pat will write notes."},
        {},
        "Summarize the transcript in options.max_sentences sentences. Use the shape "
        '{"summary": string, "action_items": [string], "decisions": [string]}.',
    ),
    "document": Template(
        "Document to structured JSON",
        text.TextInput,
        text.DocumentConfig,
        pure(text.document),
        {"text": "Account: Example Co\nReference: A-42"},
        {"keys": ["Account", "Reference"]},
        "Extract the keys listed in options.keys as strings or null. Use the shape "
        '{"fields": {key: string or null}}.',
    ),
}


def validate(schema: type[BaseModel], values: dict[str, Any]) -> BaseModel:
    try:
        return schema.model_validate(values)
    except ValidationError as exc:
        locations = ", ".join(
            ".".join(map(str, error["loc"])) or "body" for error in exc.errors()[:8]
        )
        raise WorkflowError("validation", f"Invalid or missing fields: {locations}.") from exc


def provider_target(config: Settings) -> str:
    defaults = {
        "openai": "https://api.openai.com/v1",
        "anthropic": "https://api.anthropic.com/v1",
        "gemini": GEMINI_API_BASE,
        "ollama": "http://localhost:11434",
    }
    return config.llm_url.rstrip("/") or defaults.get(config.provider, "")


def approval_plan(
    template: Template, workflow: str, options: dict[str, Any], config: Settings
) -> dict[str, str] | None:
    if workflow == "form" and options.get("deliver_webhook"):
        if not config.form_webhook_url:
            raise WorkflowError(
                "delivery_config", "Set FORGE_FORM_WEBHOOK_URL before enabling delivery."
            )
        return {"kind": "webhook", "destination": config.form_webhook_url}
    if template.instruction and config.provider != "mock":
        return {
            "kind": "llm",
            "destination": provider_target(config),
            "provider": config.provider,
            "model": config.llm_model,
        }
    return None


def run(
    workflow: str, payload: dict[str, Any], options: dict[str, Any], context: Context
) -> tuple[dict[str, Any], Completion | None]:
    template = TEMPLATES[workflow]
    config = validate(template.config_schema, options)
    local, prompt_data = template.process(validate(template.input_schema, payload), config, context)
    if not template.instruction:
        return local, None
    provider: Provider = (
        MockProvider()
        if context.config.provider == "mock"
        else HttpProvider(context.config, context.client)
    )
    completion = provider.complete(
        template.instruction,
        {
            "source": prompt_data,
            "options": options,
            "local_result": local,
        },
    )
    result, applied = merge_completion(workflow, local, completion.data)
    return result, replace(completion, applied=applied)


def merge_completion(
    workflow: str, local: dict[str, Any], proposed: dict[str, Any]
) -> tuple[dict[str, Any], bool]:
    """Merge recognized fields, and report whether the provider returned any of them."""
    result = local.copy()
    applied = False
    if workflow in {"email", "ticket", "meeting"}:
        summary = proposed.get("summary")
        if isinstance(summary, str) and summary.strip():
            result["summary"] = summary.strip()[:2400]
            applied = True
    if workflow == "meeting":
        for key in ("action_items", "decisions"):
            values = proposed.get(key)
            if isinstance(values, list) and all(isinstance(value, str) for value in values):
                result[key] = [value[:250] for value in values[:20]]
                applied = True
    if workflow == "invoice":
        applied = any(key in proposed for key in local)
        for key in local:
            value = proposed.get(key)
            if isinstance(value, str) and value.strip():
                result[key] = value.strip()[:120]
    if workflow == "document" and isinstance(proposed.get("fields"), dict):
        applied = True
        fields = result["fields"].copy()
        for key, value in proposed["fields"].items():
            if key in fields and isinstance(value, str) and value.strip():
                fields[key] = value.strip()[:2000]
        result.update(fields=fields, missing=[key for key, value in fields.items() if not value])
    return result, applied
