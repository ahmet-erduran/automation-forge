# n8n workflows

Import each JSON file through n8n's file import. The files start inactive. In each **Submit to Automation Forge** node, set the URL to the API address reachable from n8n and select an HTTP Header Auth credential with header name `Authorization` and value `Bearer <operator token>`. Issue the token through `POST /api/auth/token` using a dedicated operator account. Tokens expire after the configured session lifetime, seven days at most, and the hourly flows stop working when that happens. Rotate them or use an authenticated login step with credentials managed by the n8n instance. With n8n on the same Compose network, use `http://dashboard:8080` in HTTP mode. In TLS mode, use an HTTPS address reachable by n8n that matches the certificate, and install CA trust if needed. With native n8n, use the published loopback address. Docker Desktop host routing can use `host.docker.internal` when the dashboard is reachable from the n8n container.

| File | Trigger | Configuration |
| --- | --- | --- |
| [email.json](email.json) | Manual | Submits a synthetic refund email. Replace the trigger and use a stable source ID to connect a mail system. |
| [form.json](form.json) | Authenticated inbound webhook | Attach a separate n8n Header Auth credential to **Form Webhook**. Send `{"form_id":"contact","event_id":"evt-001","fields":{"email":"reader@example.com"}}`. Each source event should supply a unique stable ID. |
| [website.json](website.json) | Hourly | Register the exact website in `FORGE_FETCH_URLS`. Update the URL and ID prefix together. Forge stores the baseline. |
| [feeds.json](feeds.json) | Hourly | Allowlist each exact feed URL. Update the ID prefix when changing the source set. |

The HTTP nodes return the accepted execution ID. Poll `GET /api/executions/{id}` or inspect the dashboard for the result. A 202 response may be waiting for manual approval. Keep downstream outbound or irreversible actions behind an explicit approval mechanism; the supplied n8n flows submit jobs and leave all Forge approvals in Forge.
