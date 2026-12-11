# Portfolio description

## One line

Self-hosted automation toolkit that runs repeatable office tasks, such as sorting email and reading invoices, with a job history and human approval before anything is sent out.

## Short version

Automation Forge runs ten ready-made workflows for email, invoices, support tickets, spreadsheets, websites, news feeds, forms, leads, meetings and documents. Jobs arrive from a web console, an HTTP API or n8n. They run in the background, and every input, setting and result is recorded.

It works offline with rules and OCR. Gemini, OpenAI-compatible, Anthropic or Ollama models are optional, and an administrator must approve each job before its data goes to one.

**Built with** Python, FastAPI, PostgreSQL, Celery, Redis, React, TypeScript, Docker Compose, Tesseract and GitHub Actions.

## Engineering worth discussing

- **No duplicate sends.** With 25 duplicate queue messages, and with a worker killed mid-request, the test receiver got each webhook once. An uncertain delivery is marked for review and is not retried.
- **Approval tied to the action.** Changing the destination or model after approval blocks the job.
- **Survives outages.** A job submitted while Redis was down was saved and finished after Redis returned.
- **Audited before release.** An independent review found eight high-severity defects. All are fixed, and the code fixes have regression tests. See the [audit report](../AUDIT_REPORT.md).

## Do not claim

It has no production users, load test or external penetration test. It serves one client per installation and has no built-in inbox or CRM connection.
