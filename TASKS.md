# Development tracker

- [x] Phase 1 — Inspect the empty workspace and choose the architecture and approval model.
- [x] Phase 2 — Implement the API, persistence, worker, authentication, logging, provider contracts and migrations.
- [x] Phase 3 — Implement and test all ten workflow templates. Import all four n8n examples in an isolated n8n container.
- [x] Phase 4 — Implement the React administration dashboard. Verify the sign-in and execution flow in a browser.
- [x] Phase 5 — Integrate and start the local Compose stack. Verify the health checks, PostgreSQL migrations, Redis and Celery execution.
- [x] Phase 6 — Run quality and dependency checks, 45 fast Python tests, 4 Compose service tests, and 2 browser tests, including file import and export.
- [x] Phase 7 — Complete documentation and record results and verification limits in [the development report](DEVELOPMENT_REPORT.md).

Python 3.12.16 was installed into the workspace. A dependency audit prompted an upgrade of `pydantic-settings` from 2.14.1 to the patched 2.14.2 release.

## Operational follow-up

- [x] Implement OCR and verify English and Turkish image-only invoices using the Compose worker.
- [x] Verify HTTPS with certificate validation, Secure cookies and an approved delivery to a loopback-only webhook receiver.
- [x] Back up PostgreSQL, restore into a fresh test database, verify policy-gated redaction and observe a structured queue-delay warning.
- [x] Run an approved workflow through each of the three API protocols backed by a real local Ollama model.
- [x] Run 49 fast tests, 5 Compose tests, 2 Playwright tests over local TLS, dependency audits and actionlint.
- [x] Back up and upgrade the local mock-mode dashboard without losing the original email record.
- [ ] Obtain authorized hosted credentials and client destinations for production acceptance.
- [x] Verify one approved HTTPS form delivery to a dedicated local n8n workflow.
- [x] Run GitHub Actions on `forge-verification`. All three jobs passed in [run 48680132668](https://github.com/ahmet-erduran/automation-forge/actions/runs/48680132668).
- [x] Verify the native Gemini adapter with one approved synthetic email on Gemini 3.1 Flash-Lite. The backend, dashboard and Compose jobs passed in [run 48684454857](https://github.com/ahmet-erduran/automation-forge/actions/runs/48684454857).
- [x] Add a [Turkish handoff and demo guide](docs/TURKCE-REHBER.md) with setup, architecture and client onboarding steps.

## v0.1.0 audit

- [x] Reproduce the install and the original test results in an isolated stack.
- [x] Run all ten workflows, OCR and the four n8n flows against synthetic local services.
- [x] Fix the eight high-severity findings, with regression tests for the code changes. See the [audit report](AUDIT_REPORT.md).
- [x] Run 85 fast tests, 5 Compose tests and 2 browser tests on the fixed build.
- [x] Add a scripted demo, a tested recovery procedure and a [release checklist](docs/RELEASE_CHECKLIST.md).
- [x] Restrict API ingress to the dashboard and its private Unix socket. Verify client-IP attribution, five HTTP and five HTTPS service tests, and two TLS browser tests.
- [x] Fast-forward the audit branch to main and push the `v0.1.0` tag after all three GitHub Actions jobs pass in [run 48810047090](https://github.com/ahmet-erduran/automation-forge/actions/runs/48810047090).
- [x] Recheck all ten workflows in an isolated local Compose stack. Verify website changes, RSS and Atom deduplication, one HTTPS fixture delivery after approval, and a ticket result in the browser. Run 85 non-service tests and 5 Compose tests.
- [x] Prepare a two-minute Turkish demo and GitHub README. Rehearse email classification, scanned PDF extraction, JSON download, and mock usage in a browser with synthetic data.
- [ ] Add a way to reject pending approvals and to disable accounts.
- [ ] Run website and feed workflows through the worker in CI.
