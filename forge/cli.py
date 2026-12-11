import argparse
import getpass
import json
import os
import re
import time
from datetime import datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from forge.auth import ROLES, password_hash
from forge.config import settings
from forge.db import Login, Sessions, User, now
from forge.logging import configure_logging
from forge.operations import logger, queue_health, retention


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage Automation Forge accounts and operations.")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("user-add")
    create.add_argument("username")
    create.add_argument("--role", choices=ROLES, default="operator")
    reset = commands.add_parser("password-reset")
    reset.add_argument("username")
    commands.add_parser("sessions-prune")
    cleanup = commands.add_parser("retention")
    cleanup.add_argument(
        "--before", type=datetime.fromisoformat, help="Explicit UTC or TZ-aware cutoff."
    )
    cleanup.add_argument(
        "--confirm",
        action="store_true",
        help="Redact terminal execution data before the given cutoff.",
    )
    watch = commands.add_parser("queue-watch")
    watch.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.command == "queue-watch":
        watch_queue(args.once)
        return
    if args.command == "retention":
        current = now()
        if args.confirm and args.before is None:
            parser.error(
                "Confirm redaction using the explicit --before timestamp from the preview."
            )
        before = args.before or current - timedelta(days=settings().retention_days)
        if before.utcoffset() is None or before > current:
            parser.error("The cutoff must be a timezone-aware timestamp in the past.")
        with Sessions.begin() as db:
            count = retention(db, before, confirm=args.confirm)
        print(
            json.dumps(
                {"redacted" if args.confirm else "eligible": count, "before": before.isoformat()}
            )
        )
        return
    with Sessions.begin() as db:
        if args.command == "sessions-prune":
            db.execute(delete(Login).where(Login.expires_at <= now()))
            return
        username = args.username.casefold()
        if not re.fullmatch(r"[a-z0-9_.-]{1,64}", username):
            parser.error(
                "Username must contain 1–64 letters, digits, underscores, periods or hyphens."
            )
        password = os.getenv("FORGE_CLI_PASSWORD")
        if password is None:
            password = getpass.getpass("Password: ")
            if password != getpass.getpass("Confirm password: "):
                parser.error("Passwords do not match.")
        if not 14 <= len(password) <= 128:
            parser.error("Passwords must contain 14–128 characters.")
        if args.command == "password-reset":
            account = db.get(User, username)
            if account is None:
                parser.error("Account does not exist.")
            account.password_hash = password_hash(password)
            db.execute(delete(Login).where(Login.username == username))
        else:
            db.add(User(username=username, role=args.role, password_hash=password_hash(password)))
            try:
                db.flush()
            except IntegrityError:
                parser.error("Account already exists.")


def watch_queue(once: bool) -> None:
    configure_logging()
    while True:
        try:
            with Sessions() as db:
                state = queue_health(db, now(), settings().queue_alert_seconds)
        except SQLAlchemyError as exc:
            logger.warning(
                "Queue monitoring cannot reach PostgreSQL", extra={"error_code": "ops_database"}
            )
            if once:
                raise SystemExit(1) from exc
        else:
            if state["alert"]:
                logger.warning(
                    "Execution queue requires attention",
                    extra=state | {"error_code": "queue_delayed"},
                )
            if once:
                print(json.dumps(state))
                return
        time.sleep(30)


if __name__ == "__main__":
    main()
