# Contributing

Install Python 3.12, uv 0.13.9, Node.js 24 and Docker Compose v2. Run commands from the repository root.

```sh
uv sync --locked --python 3.12
uv run ruff check forge migrations tests ops demo
uv run ruff format --check forge migrations tests ops demo
uv run mypy forge
uv run pytest -m 'not services' --cov=forge
npm --prefix dashboard ci --ignore-scripts
npm --prefix dashboard run build
```

Create migrations with `uv run alembic revision --autogenerate -m "describe the change"` against the previous schema and review the generated operations. Run the migration round-trip test. Update both lockfiles when dependency manifests change. Keep integration fixtures deterministic and route network traffic through test transports.

The Compose integration job in GitHub Actions documents the repeatable service and browser setup. For local service tests, use an isolated stack, set `FORGE_FORM_WEBHOOK_URL=https://receiver.example/webhook`, create admin, operator and viewer test accounts with the same fresh test-only password, and set `FORGE_TEST_URL` and `FORGE_TEST_PASSWORD`. Run `uv run pytest -m services` followed by `npm --prefix dashboard run test:e2e` after installing Playwright Chromium. You can select an installed browser using `FORGE_BROWSER_CHANNEL`, for example `msedge`.

When adding a template, register its schemas, configurable defaults, handler, sample and approved-action plan if applicable. Add fixture-driven tests, a usage example and a safe error mapping. Open pull requests with relevant verification output and deliberate behavior changes.
