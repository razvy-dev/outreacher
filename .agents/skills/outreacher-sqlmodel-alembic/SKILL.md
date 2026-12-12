---
name: outreacher-sqlmodel-alembic
description: >-
  SQLModel and Alembic database conventions for Outreacher. Use when creating
  or modifying table models, database sessions, Alembic migrations, or seed
  data in backend/app/.
---

# Outreacher SQLModel & Alembic Workflow

The backend uses synchronous `SQLModel` with `psycopg[binary]` (`postgresql+psycopg://`) configured in `backend/app/core/config.py` and `backend/app/core/database.py`.

## Database Session & Config Rules

- `Settings._use_psycopg_driver` in `app/core/config.py` normalizes `postgres://` and `postgresql://` URLs to `postgresql+psycopg://`. Keep database access synchronous via `SessionDep` (`Annotated[Session, Depends(get_session)]`) unless the project explicitly adopts an async driver.
- Keep `pool_pre_ping=True` on the SQLModel engine (`app/core/database.py`).
- For seed/bootstrap data, update `app/initial_data.py` idempotently (check existence before creating).

## Adding or Modifying Table Models

1. Define `table=True` models in `backend/app/modules/<feature>/models.py`.
2. **Ensure Alembic discovers the model**: `backend/app/alembic/env.py` uses `target_metadata = SQLModel.metadata` with `compare_type=True`. Currently `env.py` only loads `SQLModel` metadata from modules already imported at runtime.
   - Before running `alembic revision --autogenerate`, verify that your `models.py` module is imported in `backend/app/alembic/env.py` (or a central model registry imported by `env.py`) so `SQLModel.metadata` contains every table.
3. Keep `backend/app/alembic/` excluded from Ruff/Mypy (already configured in `backend/pyproject.toml`), but review every generated migration in `backend/app/alembic/versions/` before committing.

## Migration Commands

Run migrations from the repository root using Docker Compose so PostgreSQL and dependencies match the stack:

```bash
# Generate a migration after model changes
docker compose run --rm backend uv run alembic revision --autogenerate -m "Describe the change"

# Apply pending migrations and run initial_data.py
docker compose run --rm backend bash scripts/prestart.sh
```

## Verification

1. Inspect the generated file in `backend/app/alembic/versions/` to verify both `upgrade()` and `downgrade()` reflect only intended schema changes (no accidental table drops from unimported models).
2. Run `prestart.sh` or `alembic upgrade head` against the dev database and confirm `alembic current` matches `head`.
