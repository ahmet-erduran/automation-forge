# Automation Forge

Automation Forge is a self-hosted toolkit for building business automations on a reusable foundation. It can classify a support email, extract fields from a scanned invoice, or turn a spreadsheet into a report. The same dashboard, API, and background workers handle all ten workflows.

[2 dakikalık Türkçe demo](docs/DEMO-2-DAKIKA.md) · [Türkçe kurulum ve proje rehberi](docs/TURKCE-REHBER.md) · [Release v0.1.0](https://github.com/ahmet-erduran/automation-forge/tree/v0.1.0)

![Automation Forge execution history and structured fields extracted from a synthetic invoice with OCR](docs/images/invoice-demo.png)

## What you can do

- **Run ten workflows.** Classify and summarize email, extract invoices, triage support tickets, report on Excel or CSV files, monitor websites, aggregate RSS and Atom feeds, process forms, qualify CRM leads, summarize meetings, and extract structured JSON from documents.
- **Work from the dashboard, API, or n8n.** Run jobs, inspect input and configuration snapshots, download results, and review errors, token usage, and estimated costs.
- **Start offline.** The default mock mode uses local rules and OCR. Optional providers include OpenAI-compatible APIs, Anthropic, Gemini, and Ollama.
- **Keep outbound actions under review.** An administrator reviews the submitted data and destination, then approves each model request or outbound form delivery. Each installation serves one client or trusted team.

See the [workflow catalog](docs/WORKFLOWS.md) for sample inputs and outputs, or follow the [five-minute walkthrough](docs/DEMO.md).

## Quick start

1. Install Docker with Compose v2. Clone this repository and open its folder. Copy `.env.example` to `.env` (`Copy-Item .env.example .env` on PowerShell, or `cp .env.example .env` on a POSIX shell).
2. Set `POSTGRES_PASSWORD` to a unique alphanumeric value of at least 24 characters. Keep the default `FORGE_PROVIDER=mock` for offline operation.
3. Start the stack and create an admin. Enter a unique passphrase of 14–128 characters when prompted.

   ```sh
   docker compose up -d --build --wait
   docker compose exec api python -m forge.cli user-add admin --role admin
   ```

4. Sign in at [http://127.0.0.1:8080](http://127.0.0.1:8080). Open **Workflows**, select **Email classification**, and run the example. The dashboard opens **Executions** automatically. Use **Refresh** if the job is still running, then choose **View** to inspect or download the result. `python demo/run.py` checks nine synthetic jobs at once. The invoice and report editors also accept local file uploads.
5. Open the [API docs](http://127.0.0.1:8080/docs), the [OpenAPI document](http://127.0.0.1:8080/openapi.json), or the [readiness endpoint](http://127.0.0.1:8080/api/health/ready).

Run `docker compose logs -f api worker scheduler` to follow workflow events and `docker compose down` to stop the local stack while retaining database volumes. The application runs migrations before serving requests. On a persistent installation, back up PostgreSQL before upgrading.

## Architecture

The React and TypeScript dashboard and external integrations submit jobs through FastAPI. PostgreSQL stores jobs, approvals, configuration snapshots, and results. Celery workers consume jobs from Redis and write results to PostgreSQL. Celery Beat schedules dispatch and recovery. Workflow handlers use local processing or the configured integration. Docker Compose starts the services and runs Alembic migrations.

```mermaid
flowchart LR
    UI["React dashboard"] --> API["FastAPI"]
    N8N["n8n or HTTP clients"] --> API
    API --> DB[("PostgreSQL")]
    API --> Queue[("Redis")]
    Beat["Celery Beat"] --> Queue
    Queue --> Worker["Celery worker"]
    Worker --> DB
    Worker --> Workflows["Templates, OCR and approved integrations"]
```

[Architecture and dispatch details](ARCHITECTURE.md) · [Operations runbook](ops/README.md)

## Roles and approvals

| Role | Permissions |
| --- | --- |
| Viewer | Workflow list, execution summaries, errors and usage totals |
| Operator | Viewer access, manual runs and full execution details |
| Admin | Operator access, workflow defaults and execution approvals |

Use `docker compose exec api python -m forge.cli user-add USER --role operator` for an integration account. Live LLM processing and form webhooks require an explicit admin approval for each execution. Inspect the input, options and destination in execution details, confirm the authorization checkbox, and choose **Approve execution**. The offline mock performs local processing. Website and feed jobs make read-only requests to administrator-allowlisted HTTPS URLs.

## API usage

Use `POST /api/auth/token` with a JSON username and password to obtain a short-lived token. Set `Authorization: Bearer <token>` on subsequent calls. Issue a dedicated token for each operator integration and keep it out of source control and URLs. For browser automation, use the same-origin session endpoint and let the browser manage its HttpOnly cookie.

| Action | Endpoint |
| --- | --- |
| Discover templates and examples | `GET /api/workflows` |
| Set workflow defaults | `PUT /api/workflows/{slug}/config` |
| Submit a job | `POST /api/workflows/{slug}/executions` |
| List execution summaries | `GET /api/executions?limit=20&offset=0&state=succeeded` |
| Read stored input and output | `GET /api/executions/{id}` |
| Authorize queued outbound work | `POST /api/executions/{id}/approval` with `{"confirm":true}` |
| View failures and usage | `GET /api/errors` and `GET /api/stats` |
| Revoke the current token | `DELETE /api/auth/session` |

For example, send this body to `POST /api/workflows/email/executions`.

```json
{
  "input": {"subject": "Refund request", "body": "I paid twice. Can you refund one payment?"},
  "options": {"max_sentences": 2},
  "idempotency_key": "email-import-001"
}
```

The API returns 202 and an execution ID. Poll for the result. Idempotency keys are scoped to the submitting account. A replay of the same request returns the original execution. A changed request with the same key gets 409. Options supplied at submission override saved defaults for that execution.

## Provider configuration

| Provider | Environment | Endpoint format |
| --- | --- | --- |
| Mock | `FORGE_PROVIDER=mock` | Local deterministic processing, zero tokens and cost |
| OpenAI-compatible | `FORGE_PROVIDER=openai`, `FORGE_LLM_MODEL`, `FORGE_LLM_API_KEY` | HTTPS base through `/v1` or the compatible gateway prefix. Forge appends `/chat/completions`. |
| Anthropic | `FORGE_PROVIDER=anthropic`, `FORGE_LLM_MODEL`, `FORGE_LLM_API_KEY` | HTTPS base through `/v1`. Forge appends `/messages`. |
| Gemini | `FORGE_PROVIDER=gemini`, `FORGE_LLM_MODEL`, `FORGE_LLM_API_KEY` | Native Google HTTPS `/v1beta` base. Forge appends `/models/{model}:generateContent` and counts reported thinking tokens as output usage. |
| Ollama | `FORGE_PROVIDER=ollama`, `FORGE_LLM_MODEL` | Server origin. Forge appends `/api/chat`. Set `FORGE_LLM_URL` to a host reachable by the worker, such as `http://host.docker.internal:11434` on Docker Desktop when configured to accept that connection. |

Set timeouts, retry count and output token limits through [the environment example](.env.example). Enter the provider's input and output prices in USD per million tokens to enable useful cost estimates. Prices default to zero and estimates use usage reported by the final provider response. A provider may bill timed-out or retried attempts separately. OpenAI-compatible servers must implement JSON object mode and accept `max_completion_tokens`. Select a compatible model before enabling production traffic.

If a model reply has no usable fields, the job keeps its local result and shows `llm_ignored`. The reported tokens still count.

## Limitations

- Local summaries are the first sentences of the text. Categories match whole keywords, so `payment` does not match `payments`. Tune the keywords for each client.
- Invoice extraction reads labeled English and Turkish fields. Other layouts return null and need review.
- A pending approval can be approved but not rejected, and retention does not clear it.
- There is no command to disable an account or change its role. `password-reset` ends its sessions.
- API tokens last at most seven days, so a scheduled integration must renew its token.
- The n8n examples submit jobs. They do not fetch results.
- It has not been load tested or used in production.

## Project documentation

- [Template usage, inputs and outputs](docs/WORKFLOWS.md)
- [n8n integration and JSON imports](n8n/README.md)
- [Operations runbook for TLS, backups, retention and queue alerts](ops/README.md)
- [Product requirements](PRD.md), [architecture](ARCHITECTURE.md), and [project guide](PROJECT_GUIDE.md)
- [Development and quality checks](CONTRIBUTING.md), [security and deployment notes](SECURITY.md), [change history](CHANGELOG.md), [development tracker](TASKS.md), and [verification report](DEVELOPMENT_REPORT.md)
- [Audit report](AUDIT_REPORT.md), [release checklist](docs/RELEASE_CHECKLIST.md), and [portfolio description](docs/PORTFOLIO.md)
- [MIT license](LICENSE)
