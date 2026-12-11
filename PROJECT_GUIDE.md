# Automation Forge project guide

## Reading the code

Start with the submit and approval routes in `forge/api.py`. They resolve the template in `forge/workflows/registry.py`, validate the JSON using Pydantic and save the normalized input, applicable configuration and intended outbound action. The registry wraps pure processing functions and gives source adapters a bounded HTTP client. The API exposes the same schemas to the dashboard so the UI can display the current contract.

Next, follow the `forge.dispatch` and `forge.execute` tasks in `forge/worker.py`. Dispatch scans PostgreSQL through an index on status and availability, sets a short publication reservation, and publishes only the execution ID to Redis. The worker uses an atomic state update with `RETURNING` to claim a lease. Result completion uses the claim as a condition. Worker restarts and repeated broker delivery therefore preserve the database as the authority.

Finally, trace `HttpProvider.complete` in `forge/llm.py`. Adapters translate the common message into Gemini content generation, OpenAI-compatible chat completions, Anthropic messages or Ollama chat. Usage parsing yields a `Completion`. The template merges bounded and recognized fields into its local result. Malformed model text falls back to the local result while retaining known token counts. Errors in provider transport and envelopes become safe error codes. An approval records the intended provider, destination and model for the job.

## A concrete data flow

1. The dashboard fetches `GET /api/workflows` and displays demo input and options.
2. An operator submits the email example and receives a 202 and ID.
3. In mock mode, the stored execution is immediately eligible and processing remains local. With a live model, an admin reviews the stored data and authorizes the destination before the execution can become eligible.
4. A Celery worker claims the job. Local classification tests keywords and generates an extractive summary. When configured and approved, the provider can replace the summary with a JSON response.
5. The worker saves the result, duration timestamps, and usage. The UI fetches the job and totals through the API. Errors link back to execution IDs available in the logs.

```mermaid
sequenceDiagram
    participant U as Operator
    participant A as Forge API
    participant D as PostgreSQL
    participant R as Redis
    participant W as Celery worker
    U->>A: Submit email with idempotency key
    A->>D: Commit input and options
    A-->>U: 202 with execution ID
    W->>D: Reserve queued publications after Beat tick
    W->>R: Publish execution ID
    R->>W: Deliver ID
    W->>D: Claim, process and commit result
    U->>A: Read execution
    A->>D: Read persisted result
    A-->>U: Category, summary and usage
```

## Implementation decisions

| Decision | Reason and trade-off |
| --- | --- |
| PostgreSQL is the durable queue index | API availability is independent of an immediate broker publish. Polling adds up to a dispatch interval under normal load, and queue depth should be monitored. |
| Fixed template registry | Deployable code is reviewed as code. Business parameters remain editable. Adding a new executable template requires a release. |
| Role-based, opaque sessions | Revocation and role validation occur server-side for every request. Database access is required for authenticated calls. |
| Approval bound to input and destination | Integration retries and UI shortcuts cannot authorize jobs. Approved jobs with ambiguous outcomes fail instead of silently replaying. |
| Rules plus optional LLM | Local results make development and CI deterministic. Business-critical fields such as email category and ticket priority remain controlled by rules. |
| Configured per-million-token prices | Model pricing varies by deployment. The estimate captures reported final usage with the configured rates and can differ from an invoice. |
| n8n at the integration boundary | Business teams can schedule or route external events with familiar n8n nodes. Core state and approvals remain in Forge and do not depend on n8n. |

## Operating and extending a deployment

Use `docker compose ps`, `docker compose logs api worker scheduler monitor` and the readiness endpoint to diagnose local services. Queue-age warnings count ready jobs. Jobs waiting for approval remain visible in execution history. Search application logs for the execution ID. The [operations runbook](ops/README.md) covers HTTPS, backup and confirmed retention before ingesting client records.

Add business rules in the relevant template config or extend the registry with a typed handler. A new adapter that transmits messages or makes irreversible changes must add a validated approval plan, bind the destination to stored snapshots, and handle ambiguous outcomes. Build fixture responses for success, transport failure and malformed payloads. See [the architecture](ARCHITECTURE.md), [security notes](SECURITY.md) and [contribution guide](CONTRIBUTING.md).

## Technical interview questions

1. What happens when the API commits a job just before Redis becomes unavailable? Explain how the dispatcher eventually publishes the persisted row.
2. What prevents two Celery deliveries from running the same job? Explain the conditional claim, lease expiry, retry delay and claim-fenced completion.
3. Can a form webhook provide exactly-once delivery across two systems? Discuss receiver idempotency, ambiguous acknowledgments and explicit reapproval of any replacement run.
4. Why bind approvals to destinations and configuration snapshots? Describe a race between approval and a provider/model change.
5. Why separate transport retries from execution retries? Discuss read-only source failures, LLM billing and the choice to avoid replaying an approved webhook.
6. How do browser sessions resist CSRF and credential theft? Compare same-site HttpOnly cookies, the required custom header, the proxy boundary and server-side token hashes.
7. How might multi-tenant isolation alter the schema and queries? Compare separate deployments with row-level security and tenant-aware credentials.
8. What keeps an LLM response from changing execution flow? Discuss fixed allowed output fields, typed validation and the absence of tool invocation by provider output.
9. How would you detect a worker backlog despite a successful readiness probe? Describe queue age, throughput and a scheduled synthetic job.
10. How would you move this application toward higher scale? Consider task routing, isolated document workers, retention, a dedicated scheduler, and alerting.
