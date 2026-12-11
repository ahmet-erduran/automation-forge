"""Back up Forge PostgreSQL and restore into a new database through Docker Compose."""

import argparse
import os
import re
import shutil
import subprocess  # noqa: S404 — fixed PostgreSQL commands through Compose
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import BinaryIO


def execute(
    compose: list[str],
    args: list[str],
    *,
    source: BinaryIO | None = None,
    target: BinaryIO | int | None = None,
) -> None:
    subprocess.run(  # noqa: S603 — fixed command and arguments, no shell
        [*compose, "exec", "-T", "db", *args],
        stdin=source,
        stdout=target,
        check=True,
    )


def backup(compose: list[str], destination: Path) -> None:
    if destination.exists():
        raise FileExistsError(f"Backup already exists: {destination}")
    temporary = None
    try:
        with NamedTemporaryFile(
            dir=destination.parent, suffix=".dump.partial", delete=False
        ) as output:
            temporary = Path(output.name)
            execute(compose, ["pg_dump", "-U", "forge", "-Fc", "forge"], target=output.fileno())
            output.flush()
            os.fsync(output.fileno())
        # Publish a complete dump without replacing a file another process created.
        os.link(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def restore(compose: list[str], source: Path, target: str) -> None:
    if target == "forge" or re.fullmatch(r"[a-z][a-z0-9_]{0,62}", target) is None:
        raise ValueError("Choose a new PostgreSQL database name other than forge.")
    with source.open("rb") as archive:
        execute(compose, ["pg_restore", "--list"], source=archive, target=subprocess.DEVNULL)
        archive.seek(0)
        execute(compose, ["createdb", "-U", "forge", "--", target])
        execute(
            compose,
            [
                "pg_restore",
                "-U",
                "forge",
                "--single-transaction",
                "--no-owner",
                "--no-privileges",
                "--dbname",
                target,
            ],
            source=archive,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", help="Compose project name. Defaults to the current project.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("backup").add_argument("file", type=Path)
    recover = commands.add_parser("restore")
    recover.add_argument("file", type=Path)
    recover.add_argument("--database", required=True)
    recover.add_argument("--confirm", required=True, help="Repeat the new database name.")
    args = parser.parse_args()
    if args.command == "restore" and args.confirm != args.database:
        parser.error("Repeat the target database name in --confirm.")
    docker = shutil.which("docker")
    if not docker:
        parser.error("Docker CLI is required.")
    compose = [docker, "compose"]
    if args.project:
        compose.extend(["--project-name", args.project])
    try:
        if args.command == "backup":
            backup(compose, args.file)
        else:
            restore(compose, args.file, args.database)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\n")
    print(
        f"Backup saved to {args.file}"
        if args.command == "backup"
        else f"Restored database {args.database}"
    )


if __name__ == "__main__":
    main()
