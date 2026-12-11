# Independent audit of Automation Forge 0.1.0

**Date** 2026-12-11 · **Audited commit** `df58d9d` · **Fixes** branch `audit/v0.1.0-rc`

## Verdict

The branch is ready to become v0.1.0 as a portfolio project and a foundation for client work, once it is merged and CI passes. It is not ready to run a client's live data without the [client checklist](docs/RELEASE_CHECKLIST.md#before-any-client-uses-it).

The implementation is real. All ten workflows, OCR, the approval flow and the n8n files work. The audit found no critical defects and eight high-severity ones. Most of those returned a wrong result with a success status, which the original tests did not check for.

## Method

Two isolated Docker stacks ran the original and the fixed code with synthetic data. A local HTTPS server stood in for websites, feeds and the webhook receiver, and n8n 2.44.3 ran in its own container. No live model, webhook or client system was contacted. Package and image downloads, dependency audits and a Git fetch used the network.

## High severity, all fixed

| ID | Problem | Evidence on the original code | Fix |
| --- | --- | --- | --- |
| H1 | A crafted invoice could stall all processing. The pattern for the total took cubic time on spaces, and the job was retried after each timeout. | Two 7.6 KB PDFs held both worker slots. An unrelated email waited 145 s while health reported `ok`. | Linear patterns, and a 120 s limit that fails the job without a retry. The same email now takes 4 s. |
| H2 | Invoices could report tax as the total. | `Total Tax 20.00` above `Total: 120.00` returned `Tax 20.00`. | Tax labels are excluded, and following text is no longer captured. |
| H3 | Website monitoring missed every change on pages that omit `</head>`, which HTML allows. | Two different pages had the same digest as an empty page. | Body content now ends the head. A page without visible text is an error. |
| H4 | Excel reports could drop rows and columns without warning. | A file that declared the range `A1:B2` was read only to that range. Blank formatted rows were also counted. | The declared range is ignored and blank rows are skipped. |
| H5 | A model's answer could be discarded without notice while its tokens were counted. | JSON in a Markdown fence, cut-off JSON and unexpected field names all ended as `succeeded` with the local result. | Prompts name the fields, fenced JSON is accepted, and an unused reply is marked `llm_ignored`. |
| H6 | Webhook addresses, which often contain a secret, reached viewers and logs. Database errors logged record values. | The full address was in `GET /api/executions` for a viewer and in the worker log. Query values were in the API log. | The address appears only in execution details. HTTP client and query values are no longer logged. |
| H7 | One client could block sign-in for everyone, because all clients shared one limit. | Ten bad logins from one container gave a valid login from the host HTTP 429. | The limit uses the real client address, with and without the TLS overlay. A forged `X-Forwarded-For` does not bypass it. |
| H8 | Restoring a backup could resend webhooks, and the runbook did not explain how to bring a restored database into service. | Promoting a restored backup raised deliveries of one approved form from 1 to 2. | A tested [recovery procedure](ops/README.md#recover-from-a-backup) closes those jobs first. It is a manual step. |

## Medium severity

| ID | Problem | Status |
| --- | --- | --- |
| M1 | Email subjects and ticket titles over 80 characters were rejected. | Fixed. The limit is 998. |
| M2 | Every checkout built the same image tag, so one client's build could replace another's on a shared host. | Fixed. The tag includes the Compose project name. The default project keeps its tag. |
| M3 | A pending approval cannot be rejected, and retention never clears its data. | Open. |
| M4 | There is no command to disable an account or change its role. | Open. `password-reset` ends its sessions. |
| M5 | A hostile PDF can still hold one of two worker slots for up to 120 s. | Open. Documented. |
| M6 | API tokens last at most seven days, so scheduled n8n flows stop. The flows submit jobs and do not fetch results. | Open. The Turkish guide claimed otherwise and is corrected. |
| M7 | CI does not run website, feeds, recovery or the command-line tool. | Open. The audit ran all of these except `retention` and `password-reset` by hand. |

## Low severity, open

- A null character in an idempotency key or the `state` filter returns HTTP 500 instead of 422.
- `/docs` and `/openapi.json` are readable without signing in, and `/docs` loads scripts from a CDN.
- The TLS overlay does not send HSTS, container logs have no size limit, and expired sessions need a manual prune.
- An administrator can approve a job they submitted.
- Emails with an empty subject are rejected. Source responses such as HTTP 503 are not retried.
- Keywords match whole words only. Amounts such as `1.234,56` are rejected in spreadsheet columns.

## Security review

| Area | Result |
| --- | --- |
| Authentication and roles | Every data endpoint returned 401 without a session. Viewers and operators were refused configuration and approval. Passwords use scrypt and session tokens are stored hashed. |
| SSRF | Seven bypass attempts through `website`. Six were refused, covering other paths, plain HTTP, credentials, fragments, loopback and `file:`. An explicit `:443` is the same allowlisted address. Redirects are not followed. The allowlist trusts DNS, so a listed host that resolves to a private address would be fetched. |
| Webhook delivery | The destination is fixed by the administrator and HTTPS only. |
| Secrets | No key patterns, private files or current local passwords in Git history. |
| File uploads | Decompression bombs, XML entities, encrypted and malformed files fail safely. See H1 and M5 for processing time. |
| Prompt injection | Model output can fill only fixed text fields. An injected `category` and `delivery_status` were ignored. Model text can still be wrong, so a person should check extracted amounts. |
| Retries and duplicates | 25 duplicate messages caused one delivery. A worker killed during delivery left one delivery and `outcome_unknown`. Safe jobs resumed after a lost worker and a Redis outage. |
| Backup | Restored record counts and a content hash matched. A truncated archive and an overwrite were refused. |

## Documentation against reality

Original test counts, coverage above 80%, the ten workflows, OCR, provider formats and the n8n import were confirmed. Corrected claims are the n8n result polling and the clone branch in the Turkish guide.

"AI automation" needs context. By default no model runs. Summaries are the first sentences of the text, and categories come from keywords. The README now says so.

Not rechecked are the original report's hosted Gemini call, local Ollama runs and public website and feed reads. Provider formats were checked only against simulated responses.

## Test results

| Check | Original `df58d9d` | Fixed branch |
| --- | --- | --- |
| Fast Python tests | 50 passed | 85 passed |
| Compose service tests | 5 passed | 5 passed |
| Browser tests (Microsoft Edge) | 2 passed | 2 passed |
| Lint, formatting, types, dashboard build | Passed | Passed |
| Python and npm audits | No known vulnerabilities | Dependencies unchanged |
| Scripted demo | Not available | 9 of 9 passed |

Before the fixes, 33 of the 35 new tests failed. The invoice tests failed because they call a new function, so the live and offline runs above are the evidence for H1 and H2. GitHub Actions has not run on the branch because nothing was pushed.

## Upgrade notes

- Rebuild with `docker compose up -d --build --wait`. There are no database migrations.
- `approval` is no longer in execution lists or in submit and approve responses. Read it from `GET /api/executions/{id}`.
- Pages affected by H3 report one change on the next run, because their old digest was wrong.
- Pages that build their text with JavaScript now fail with `source_no_text` until `visible_text` is set to false.
