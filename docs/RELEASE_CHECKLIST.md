# v0.1.0 release candidate checklist

Checked items were verified on 2026-12-11 on the `audit/v0.1.0-rc` branch. The [audit report](../AUDIT_REPORT.md) has the evidence.

## Verified

- [x] Clean clone installs from the README and reaches a healthy state.
- [x] Lint, formatting, type checks, and the fast, Compose and browser suites pass.
- [x] All ten workflows and English and Turkish OCR settings run through the worker.
- [x] All four n8n files import into n8n 2.44.3 and submit jobs.
- [x] No known vulnerabilities in the locked Python and npm dependencies.
- [x] No secrets in Git history. `.env`, dumps and `ops/private/` are ignored.
- [x] Backup, restore and promotion to the live database tested.
- [x] High-severity audit findings fixed.

## Before tagging

- [ ] Review and merge `audit/v0.1.0-rc` into `main`.
- [ ] Confirm that GitHub Actions passes on the merged commit.
- [ ] Enable private vulnerability reporting, which `SECURITY.md` refers to.
- [ ] Decide whether the repository becomes public.
- [ ] Tag `v0.1.0` and publish the changelog entry as the release notes.

## Before any client uses it

- [ ] Use HTTPS, unique credentials and a separate installation for the client.
- [ ] Test extraction on the client's own documents and agree who checks missing fields.
- [ ] Schedule backups and rehearse the [recovery procedure](../ops/README.md#recover-from-a-backup).
- [ ] Agree on retention, and on how pending approvals are cleared.
- [ ] Send `monitor` logs to an alerting system.
- [ ] Test the chosen model provider with approved sample data.
