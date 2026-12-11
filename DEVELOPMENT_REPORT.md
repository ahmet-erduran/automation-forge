# Automation Forge 0.1.0 development report

> This is the original implementation report. The later [audit report](AUDIT_REPORT.md) has the current test results and known limitations.

## Delivered

- Ten working templates for email, PDF invoices, support tickets, spreadsheet reports, website monitoring, feed aggregation, forms, lead qualification, meetings and document extraction. Each template has Pydantic input and configuration schemas, a synthetic example, documented outputs and automated coverage.
- FastAPI, SQLAlchemy and three Alembic migrations, with PostgreSQL execution records, Redis, Celery workers and scheduled dispatch. Submissions use scoped idempotency keys, configuration snapshots, worker claims and failure recovery.
- Role-based accounts, expiring browser and API sessions, sign-in throttling, and explicit recorded approvals for live LLM processing and outbound form webhooks.
- OpenAI-compatible, Anthropic, Ollama and an offline mock provider, with configurable timeouts and retries, provider-reported token counts and configured cost estimates.
- A React/TypeScript console for workflow settings, manual execution, file inputs, execution and error history, JSON result download, approval review and usage.
- Docker Compose, locked Python and npm dependencies, four importable n8n workflows, GitHub Actions, the MIT license and project documentation.
- Bounded Poppler/Tesseract OCR, an HTTPS overlay, PostgreSQL backup and restore tooling, explicit execution data redaction, and queue-delay warnings.

## Verification

| Check | Observed result |
| --- | --- |
| Python 3.12.16 | 50 unit and in-process integration tests passed, including the Gemini request and token accounting contract |
| Full Compose stack | 5 service tests passed over HTTPS. English and Turkish image-only invoices also succeeded through native OCR |
| Browser | 2 Playwright tests on Microsoft Edge passed over HTTPS, covering sign-in, execution, history, usage, sign-out, CSV upload, JSON download and approval review |
| Database | Upgrade, metadata comparison and downgrade tested on SQLite. PostgreSQL reported revision `0003` and no schema drift. An archive restored to a fresh test database |
| Python quality | Ruff lint and format checks, plus mypy, passed |
| Dashboard quality | TypeScript and the Vite production build passed |
| CI workflow | Local actionlint and shell checks passed. GitHub-hosted backend, dashboard and Compose jobs passed with Gemini included in [run 48684454857](https://github.com/ahmet-erduran/automation-forge/actions/runs/48684454857) |
| Security | Locked Python and npm audits reported no known vulnerabilities. Ruff security rules and a targeted credential-pattern scan passed |
| n8n | All four JSON files imported into local n8n 2.44.3. A separate n8n test workflow received exactly one approved HTTPS POST from Forge and recorded a successful execution |
| Public read-only sources | The sample website returned a SHA-256 digest, and the canonical W3C feed returned 20 items through the worker adapters |
| Operational validation | HTTPS, Secure session cookies, one approval-gated live webhook to a private local receiver, terminal record redaction, and a structured queue-age warning |
| Local LLM inference | Approved email runs completed through the Ollama native, OpenAI-compatible and Anthropic-compatible APIs backed by the local Qwen 2.5 model |
| Hosted Gemini | One approved synthetic email succeeded on Gemini 3.1 Flash-Lite through the native adapter, with 147 input and 37 output tokens and an estimated $0.00009225 at standard paid rates |

The local Ollama test exercised real model inference through all three API protocols. Hosted model accounts and a client-owned webhook still require their deployment credentials and approved destinations. The n8n verification covered import and delivery to a dedicated local receiver. CI checks ran locally before GitHub publication. The fast suite emits a Starlette warning about its legacy HTTP client test integration.

## Setup

Copy `.env.example` to `.env`, set a unique alphanumeric `POSTGRES_PASSWORD` of at least 24 characters, and keep `FORGE_PROVIDER=mock` for the first run.

```sh
docker compose up -d --build --wait
docker compose exec api python -m forge.cli user-add admin --role admin
```

Provide a 14–128 character admin passphrase. Visit the [local dashboard](http://127.0.0.1:8080), submit the sample email, and inspect the result under **Executions**. See [README](README.md) and [workflow usage](docs/WORKFLOWS.md) for configuration and API examples.

## Remaining work and recommended order

1. Validate the client's hosted model, webhook destination and representative invoice layouts with approved staging data.
2. Provision the client's DNS and TLS certificate, export monitor logs to the client's alerting system, and set backup and approved-redaction schedules. See [deployment operations](ops/README.md).
3. Profile throughput and crash recovery under expected load before production traffic.
