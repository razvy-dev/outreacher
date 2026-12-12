---
name: outreacher-backend-checks
description: >-
  Outreacher backend tooling, static checks, and OpenAPI client sync. Use when
  installing Python dependencies with uv, running mypy/ty/ruff checks, or
  updating the frontend hey-api client after backend API changes.
---

# Outreacher Backend Checks & OpenAPI Sync

## Dependency Management (`uv`)

Manage Python dependencies exclusively from `backend/` using `uv` (Python `>=3.14`):

```bash
cd backend
uv add <package>
uv remove <package>
uv sync --locked
```

Restart the `backend`, `worker`, and `scheduler` containers after changing `pyproject.toml` / `uv.lock` so container `.venv` volumes resync.

## Linting, Formatting, and Type Checking

`backend/pyproject.toml` enforces strict static analysis:
- `mypy app` (`strict = true`, excludes `alembic`)
- `ty check app` (`error-on-warning = true`)
- `ruff check app` (rules: `E`, `W`, `F`, `I`, `B`, `C4`, `UP`, `ARG001`, `T201` — `print()` is disallowed; use `logging.getLogger(__name__)`)
- `ruff format app --check`

Run all checks from `backend/`:

```bash
uv run bash scripts/lint.sh
```

Or inside Docker:

```bash
docker compose run --rm backend bash scripts/lint.sh
```

Auto-fix lint issues and format:

```bash
uv run bash scripts/format.sh
```

## Syncing the Frontend OpenAPI Client (`hey-api`)

`frontend/openapi-ts.config.ts` generates TypeScript types, Zod schemas, Fetch SDK, and TanStack Query hooks into `frontend/src/lib/api/generated/` from `/api/v1/openapi.json`.

Whenever backend routers, `schemas.py`, `ErrorResponse`, or `tags` change:

1. Ensure the backend is running (or export the OpenAPI schema).
2. Regenerate the client from `frontend/`:
   ```bash
   cd frontend && npm run api:generate
   ```
3. Never hand-edit files inside `frontend/src/lib/api/generated/`.
4. Verify `frontend/src/lib/api/api-error.ts` and hooks still type-check (`npm run lint` / `npm run build` in `frontend/`).
