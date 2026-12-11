# Deployment operations

Run commands from the repository root. The base Compose stack is a loopback development deployment. Decide who owns the certificate, backups, retention decisions and alert responses before connecting client data.

## HTTPS

Provide a PEM full chain named `tls.crt` and its private key named `tls.key` in a private directory outside source control. Ensure the key is readable by the nginx container user with UID 101. Set `FORGE_TLS_DIR` to that directory in `.env`. The certificate must cover the DNS name or IP that connects to Forge, and clients must trust its issuing CA.

```sh
docker compose -f compose.yaml -f compose.tls.yaml up -d --build --wait --remove-orphans
```

The overlay publishes only HTTPS on `FORGE_BIND_HOST:FORGE_TLS_PORT`, defaults to `127.0.0.1:8443`, and enforces Secure browser cookies. It requires Docker Compose 2.24.4 or later for the port override. The dashboard handles TLS, and `--remove-orphans` removes the separate TLS container left by an older overlay in the same project. Check the externally used name with proper certificate verification. For a private issuing CA, install trust on authorized clients. Review network exposure, DNS, certificate renewal and per-client egress outside the Compose stack. Restart the dashboard with the same Compose files after certificate rotation.

For a trusted private webhook receiver or model server, mount its issuing CA into the worker container and set `FORGE_WORKER_CA_FILE` to the PEM bundle inside the worker. The bundle supplements standard TLS trust. The optional extra CA file is configured by the deployment operator.

## Database backup and restore drill

Use an access-controlled directory and encrypted storage for backup artifacts. The application host needs Python 3.12 and Docker Compose. Backup writes a PostgreSQL custom-format archive and refuses to overwrite any file. Run with `--project NAME` before the subcommand for a nondefault Compose project.

```sh
python ops/database.py backup ops/private/forge-2026-12-11.dump
python ops/database.py restore ops/private/forge-2026-12-11.dump --database forge_restore_check --confirm forge_restore_check
docker compose exec -T db psql -U forge -d forge_restore_check -c "SELECT version_num FROM alembic_version;"
```

Prepare the destination directory before backing up. Restore accepts trusted archives and creates a new database. PostgreSQL refuses an existing target, and restore executes as a single transaction. A connection, archive or restore failure can leave the new empty target database. Inspect the restored schema and a representative execution before promoting it. Set the backup frequency and backup retention according to the deployment's recovery requirements. Redis is a dispatch broker, and PostgreSQL holds the durable execution records.

## Recover from a backup

A backup can contain approved webhooks that were still waiting when it was taken and have since been delivered. Starting the stack on it would send them again. Close those jobs before starting. These commands were tested on 2026-12-11.

1. Stop everything except the database. On a new host, run only `docker compose up -d --wait db`.

   ```sh
   docker compose stop dashboard api worker scheduler monitor
   ```

   For deployments using the TLS overlay, pass both Compose files to the stop and start commands.

2. Restore into a new database.

   ```sh
   python ops/database.py restore ops/private/forge-2026-12-11.dump --database forge_restored --confirm forge_restored
   ```

3. Close unfinished approved jobs and sign everyone out.

   ```sh
   docker compose exec -T db psql -U forge -d forge_restored -c "UPDATE executions SET status='failed', finished_at=now(), claim=NULL, error_code='outcome_unknown', error='Restored from backup. Check the receiver before resubmitting.' WHERE status IN ('queued','running') AND approved_at IS NOT NULL" -c "DELETE FROM logins"
   ```

4. Swap the databases. The old one is kept as `forge_before_restore`.

   ```sh
   docker compose exec -T db psql -U forge -d postgres -c "ALTER DATABASE forge RENAME TO forge_before_restore" -c "ALTER DATABASE forge_restored RENAME TO forge"
   ```

5. Start the stack with `docker compose up -d --wait`. Review jobs marked `outcome_unknown` against the receiver, then submit again only what is missing. Requests accepted after the backup are lost, including their idempotency keys.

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
