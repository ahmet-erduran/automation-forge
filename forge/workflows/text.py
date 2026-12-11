import re
from collections import Counter
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from forge.errors import WorkflowError

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30_000)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=998)]
Fields = Annotated[dict[Label, Any], Field(min_length=1, max_length=50)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Empty(Strict):
    pass


class TextInput(Strict):
    text: Text


class SummaryConfig(Strict):
    max_sentences: int = Field(default=3, ge=1, le=12)


class EmailInput(Strict):
    subject: Subject
    body: Text


class EmailConfig(SummaryConfig):
    categories: dict[Label, Annotated[list[Label], Field(min_length=1, max_length=20)]] = Field(
        default_factory=lambda: {
            "billing": ["invoice", "payment", "refund"],
            "support": ["issue", "broken", "help"],
            "sales": ["quote", "pricing", "demo"],
        },
        min_length=1,
        max_length=20,
    )


class TicketInput(Strict):
    title: Subject
    description: Text


class TicketConfig(EmailConfig):
    urgent_terms: list[Label] = Field(
        default_factory=lambda: ["outage", "data loss", "production down"], max_length=20
    )


class LeadInput(Strict):
    company: Label
    employee_count: int = Field(ge=1, le=100_000_000)
    budget_usd: int = Field(ge=0, le=10_000_000_000)
    industry: Label
    need: Text


class LeadConfig(Strict):
    min_employees: int = Field(default=10, ge=1)
    min_budget_usd: int = Field(default=5000, ge=0)
    preferred_industries: list[Label] = Field(default_factory=lambda: ["software"], max_length=30)
    qualified_score: int = Field(default=70, ge=1, le=100)


class FormInput(Strict):
    form_id: Label
    fields: Fields


class FormConfig(Strict):
    required_fields: list[Label] = Field(default_factory=lambda: ["email"], max_length=30)
    deliver_webhook: bool = False


class DocumentConfig(Strict):
    keys: list[Label] = Field(min_length=1, max_length=30)


def matches(term: str, text: str) -> bool:
    return (
        re.search(r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)", text.casefold()) is not None
    )


def category(rules: dict[str, list[str]], text: str) -> str:
    scores = Counter(
        {label: sum(matches(term, text) for term in terms) for label, terms in rules.items()}
    )
    label, score = scores.most_common(1)[0]
    return label if score else "other"


def summarize(text: str, count: int) -> str:
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    return " ".join(sentences[:count])[:2400]


def email(data: EmailInput, config: EmailConfig) -> dict[str, Any]:
    return {
        "category": category(config.categories, f"{data.subject} {data.body}"),
        "summary": summarize(data.body, config.max_sentences),
    }


def ticket(data: TicketInput, config: TicketConfig) -> dict[str, Any]:
    content = f"{data.title} {data.description}"
    priority = "high" if any(matches(term, content) for term in config.urgent_terms) else "normal"
    return {
        "category": category(config.categories, content),
        "priority": priority,
        "summary": summarize(data.description, config.max_sentences),
    }


def lead(data: LeadInput, config: LeadConfig) -> dict[str, Any]:
    checks = {
        "employee_count": data.employee_count >= config.min_employees,
        "budget": data.budget_usd >= config.min_budget_usd,
        "industry": data.industry.casefold()
        in {value.casefold() for value in config.preferred_industries},
        "stated_need": len(data.need.split()) >= 5,
    }
    weights = {"employee_count": 25, "budget": 40, "industry": 20, "stated_need": 15}
    score = sum(weights[key] for key, match in checks.items() if match)
    return {
        "company": data.company,
        "score": score,
        "qualified": score >= config.qualified_score,
        "criteria": checks,
    }


def form(data: FormInput, config: FormConfig) -> dict[str, Any]:
    fields = {
        key: value.strip() if isinstance(value, str) else value
        for key, value in data.fields.items()
    }
    missing = [key for key in config.required_fields if fields.get(key) in (None, "", [], {})]
    if missing:
        raise WorkflowError("form_required", "The form is missing required fields.")
    return {"form_id": data.form_id, "fields": fields}


def meeting(data: TextInput, config: SummaryConfig) -> dict[str, Any]:
    lines = data.text.splitlines()
    actions = [
        line.strip()[:250]
        for line in lines
        if re.search(r"\b(?:action|todo|follow.up)\b", line, re.IGNORECASE)
    ]
    decisions = [
        line.strip()[:250]
        for line in lines
        if matches("decided", line) or matches("decision", line)
    ]
    return {
        "summary": summarize(data.text, config.max_sentences),
        "action_items": actions[:20],
        "decisions": decisions[:20],
    }


def document(data: TextInput, config: DocumentConfig) -> dict[str, Any]:
    found: dict[str, str] = {}
    for line in data.text.splitlines():
        key, separator, value = line.partition(":")
        if separator:
            found.setdefault(key.strip().casefold(), value.strip()[:2000])
    values = {key: found.get(key.casefold()) for key in config.keys}
    return {"fields": values, "missing": [key for key, value in values.items() if not value]}
