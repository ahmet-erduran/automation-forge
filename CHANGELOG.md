# Changelog

## 0.1.0

Release candidate. See the [audit report](AUDIT_REPORT.md) for the fixes made before release.

- Changed execution summaries to leave out `approval`. Read it from `GET /api/executions/{id}`.
- Changed website monitoring to fail with `source_no_text` when a page has no visible text.
- Added a 120-second job limit, the `llm_ignored` notice, a scripted demo and a backup recovery procedure.
- Restricted Compose API ingress to a private Unix socket, with client IP and TLS handled by the dashboard proxy.

- Added the FastAPI workflow API, database-backed execution queue, Celery workers, Redis broker, Alembic migrations and stored website baselines.
- Added ten automation templates, mock and HTTP LLM providers, token and cost accounting, and approval-gated outbound actions.
- Added the React administration console, four n8n workflow imports, demo data, container deployment and CI checks.
- Added workflow documentation, architecture and operator guides under the MIT license.
- Added local OCR for scanned invoices, a TLS deployment overlay, PostgreSQL backup and restore tooling, approval-gated data retention, and independent queue-delay monitoring.
