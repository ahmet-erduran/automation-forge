# Architecture

```mermaid
flowchart LR
    Browser[React administration console] --> Proxy[Same-origin Nginx]
    N8N[n8n or API client] --> Proxy
    Proxy -->|Private Unix socket| API[FastAPI and RBAC]
    API --> DB[(PostgreSQL)]
    API --> Redis[(Redis)]
    Beat[Celery Beat] --> Redis
    Redis --> Worker[Celery workers]
    Worker --> Redis
    Worker --> DB
    Worker --> Templates[Validated template registry]
    Templates --> LLM[Mock, Gemini, OpenAI-compatible, Anthropic, Ollama]
    Templates --> Sources[Allowlisted HTTPS website and feed sources]
    Worker --> Webhook[Approved form webhook]
```

## Boundaries

- `forge/api.py` validates commands and reads projections. Workflow registry schemas are shared by the API and worker.
- `forge/db.py` owns relational state through SQLAlchemy. Alembic migrations are the schema authority. SQLite is used for the fast suite. PostgreSQL backs Compose and the concurrent integration tests.
- `forge/worker.py` handles scheduling handoff, atomic claims, retry delays, expiring leases and result persistence. Redis carries execution IDs. Business state and payloads stay in PostgreSQL.
- `forge/workflows/` contains per-template schemas and processing. The registry describes input, settings, examples and whether a template can use the configured provider.
- `forge/llm.py` adapts Gemini, OpenAI-compatible, Anthropic and Ollama HTTP protocols alongside the offline mock. `forge/adapters.py` implements bounded source reads and form delivery.
- `forge/auth.py` uses scrypt for passwords and hashed opaque session tokens. Cookie writes require a same-origin custom header. API clients use bearer tokens. Roles enforce access at the API.
- The dashboard uses build-time TypeScript checks and serves static assets through the same origin as the API. It avoids browser-side token storage and lets operators explicitly refresh job state.
- In Compose, the dashboard proxy is the HTTP and TLS ingress. It replaces forwarding headers at that boundary and connects to FastAPI on a Unix socket shared only with the API container.

## State and consistency

```mermaid
stateDiagram-v2
    [*] --> queued: local or read-only
    [*] --> awaiting_approval: live LLM or webhook
    awaiting_approval --> queued: confirmed by administrator
    queued --> running: atomic database claim
    running --> queued: retryable read or expired safe lease
    running --> succeeded: result, usage and website baseline committed
    running --> failed: workflow error or expired unsafe lease
```

Submission commits the request, validated configuration snapshot, approval target and caller-scoped idempotency key. The API can return 202 during a broker interruption. Beat schedules a recurring dispatcher, which reserves eligible publications briefly and republishes after the reservation expires. A duplicate delivery must still claim a queued row whose delay has elapsed. The claim ID fences writes from stale workers. Beat lease recovery releases safe jobs and fails approved outbound jobs with an unknown-outcome code. The 150-second worker hard limit leaves room inside the 210-second job lease. Keep these limits coordinated and use Linux prefork workers in production.

The webhook adapter makes one request per execution and provides its execution ID as an idempotency header. An interrupted request may have reached its receiver. Approvals bind to the execution snapshots and destination. A change to the configured destination or model invalidates the approval. A form's approval does not grant authority to run other workflows or send another message.

Website snapshots use URL and normalization settings as the key. A successful run stores its digest transactionally with the result. Concurrent runs compare in commit order. An explicit caller digest overrides comparison for that execution.

## Observability

Readiness queries the migrated schema and Redis. The summary API counts executions and totals usage. The errors API exposes recent safe failure messages, and the worker emits JSON events with execution IDs. An independent Compose monitor polls PostgreSQL every 30 seconds and logs `queue_delayed` when ready jobs exceed the configured threshold or leases expire. The dashboard exposes the same measurements through `GET /api/ops/queue`. Track synthetic jobs separately for idle-path readiness. Sign-in throttling uses Redis.

Scanned PDF processing invokes bounded Poppler rendering and Tesseract recognition as the non-root worker. The OCR limit bounds work independently of the total PDF page limit. Confirmed retention redacts terminal job input, options and output while preserving state, audit metadata, and idempotency. See [deployment operations](ops/README.md) for TLS, backup and retention procedures.
