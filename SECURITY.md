# Security

Report security issues privately to the repository maintainer through the hosting platform's private vulnerability reporting feature when enabled. Include the affected version, reproduction steps and impact. Redact credentials and client records.

## Deploying securely

- Run one stack per client. Viewers can see workflow descriptions and execution summaries without webhook destinations. Operators and administrators can inspect all execution inputs and results within their installation. Use separate trust boundaries for teams that must not share records.
- Use the [TLS Compose overlay](ops/README.md) with a certificate issued for the deployment address. It enables secure session cookies. Base Compose defaults to loopback HTTP. The dashboard is the network ingress and sends its own client address to FastAPI over a private Unix socket. Leave the socket volume private to the dashboard and API containers.
- Keep `.env` private. Supply unique database credentials and dedicated service accounts. Rotate LLM keys and API credentials. `python -m forge.cli password-reset USER` revokes the account's existing sessions. Run `python -m forge.cli sessions-prune` periodically.
- The fixed source allowlist must include only destinations controlled or trusted by the deployment operator. Redirects, URL credentials, alternate HTTPS ports and compressed source payloads are rejected. Apply network egress controls and trusted DNS in environments that expose internal services or accept inputs from many users. The allowlist delegates DNS trust to operators.
- Store database backups securely. Inputs, configuration snapshots, outputs and approval records are retained in PostgreSQL and may contain business or personal information. Set an installation retention policy, encrypt database storage and backups, and control backup access. Choose LLM providers and data residency according to the client's requirements.
- A job stops after 120 seconds and is not retried. A hostile PDF can still hold one of the two worker slots for that long, so limit who can submit documents.
- For untrusted documents, apply CPU and memory limits and isolate document-processing workers. The application bounds input bytes, workbook expansion, PDF page count, source response size and execution time. These bounds supplement operating-system isolation.
- For outbound actions inspect the stored input, destination and settings before approval. Investigate `delivery_unknown` and `outcome_unknown` at the receiver before submitting a replacement.
- Treat dependency audits as point-in-time checks. Track container and operating-system advisories separately. Direct integrations through the dashboard ingress. For external proxies, configure client attribution only for explicitly trusted infrastructure.
