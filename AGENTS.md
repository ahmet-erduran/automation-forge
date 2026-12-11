# Automation Forge contributor instructions

- Run commands from the repository root, with Python 3.12 for release verification.
- Keep application code in `forge/`, migrations in `migrations/`, and browser code in `dashboard/`.
- Update `TASKS.md` with actual implementation and verification status. Use fixtures for LLMs and outbound network traffic in CI.
- Keep database schema changes in Alembic. Persist workflow input and configuration snapshots for reproducible execution.
- External messages and irreversible actions require a server-side, recorded approval before dispatch.
- Follow CONTRIBUTING.md and SECURITY.md for setup and security practices.
