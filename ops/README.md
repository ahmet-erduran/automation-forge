# Deployment operations

Run commands from the repository root. The base Compose stack is a loopback development deployment. Decide who owns the certificate, backups, retention decisions and alert responses before connecting client data.

## HTTPS

Provide a PEM full chain named `tls.crt` and its private key named `tls.key` in a private directory outside source control. Ensure the key is readable by the nginx container user with UID 101. Set `FORGE_TLS_DIR` to that directory in `.env`. The certificate must cover the DNS name or IP that connects to Forge, and clients must trust its issuing CA.

```sh
docker compose -f compose.yaml -f compose.tls.yaml up -d --build --wait
```

The overlay publishes only HTTPS on `FORGE_BIND_HOST:FORGE_TLS_PORT`, defaults to `127.0.0.1:8443`, and enforces Secure browser cookies. Check the externally used name with proper certificate verification. For a private issuing CA, install trust on authorized clients. Review network exposure, DNS, certificate renewal and per-client egress outside the Compose stack. Restart the `tls` service after rotation. Transport verification uses a normal CA chain and hostname validation.

For a trusted private webhook receiver or model server, mount its issuing CA into the worker container and set `FORGE_WORKER_CA_FILE` to the PEM bundle inside the worker. The bundle supplements standard TLS trust. The optional extra CA file is configured by the deployment operator.

## Database backup and restore drill

Use an access-controlled directory and encrypted storage for backup artifacts. The application host needs Python 3.12 and Docker Compose. Backup writes a PostgreSQL custom-format archive and refuses to overwrite any file. Run with `--project NAME` before the subcommand for a nondefault Compose project.

```sh
python ops/database.py backup ops/private/forge-2026-12-11.dump
python ops/database.py restore ops/private/forge-2026-12-11.dump --database forge_restore_check --confirm forge_restore_check
docker compose exec -T db psql -U forge -d forge_restore_check -c "SELECT version_num FROM alembic_version;"
```

Prepare the destination directory before backing up. Restore accepts trusted archives and creates a new database. PostgreSQL refuses an existing target, and restore executes as a single transaction. A connection, archive or restore failure can leave the new empty target database. Inspect the restored schema and a representative execution before planning production promotion. Set the backup frequency and backup retention according to the deployment's recovery requirements. Redis is a dispatch broker, and PostgreSQL holds the durable execution records.

## Data retention

Set `FORGE_RETENTION_DAYS` to the retention window you agreed with the client. Preview eligible completed executions.

```sh
docker compose exec api python -m forge.cli retention
```

Read the resulting `eligible` and `before` fields. A human with host access can authorize irreversible redaction by repeating the exact timestamp and adding `--confirm`.

```sh
docker compose exec api python -m forge.cli retention --before "2026-09-12T00:00:00+00:00" --confirm
```

The policy redacts payload, options and result for terminal executions before that cutoff. It preserves counts, billing, status, errors, approvals and idempotency metadata, including the redaction timestamp. The command leaves queued, running and approval-pending executions intact. Review backups separately because archives taken before redaction can still contain deleted data. A PowerShell script that parses the preview JSON can use `ConvertFrom-Json -DateKind String` to preserve the ISO timestamp for the second command.

## Queue-delay alerts

The `monitor` service polls PostgreSQL every 30 seconds. It emits a JSON warning with code `queue_delayed` when an executable job waits at least `FORGE_QUEUE_ALERT_SECONDS` (default 60) or a running lease has expired. It emits `ops_database` when it cannot query PostgreSQL. The dashboard displays delayed queue status after refresh. Send monitor logs to your existing alerting system for notifications.

```sh
docker compose logs --follow monitor
docker compose exec monitor python -m forge.cli queue-watch --once
```

A ready job has reached its eligibility time. Pending approvals and future retry delays have their own states. Pair queue alerts with a synthetic workflow and monitor the monitor service itself to catch host outages or an idle worker that stopped consuming.
