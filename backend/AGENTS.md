# Outreacher Backend Agent Rules

This directory contains a Python 3.14+ FastAPI backend using SQLModel, Alembic, Taskiq (Redis), and `uv`.

## Architecture & Conventions

- **Feature modules**: Add business features under `app/modules/<feature>/` following `router.py -> service.py -> repository.py -> models.py`, with request/response contracts in `schemas.py`. Register routers in `app/api/router.py`.
- **Route IDs & OpenAPI**: `app/main.py` defines `custom_generate_unique_id` as `f"{route.tags[0]}-{route.name}"`. Every `APIRouter` or route **must** set non-empty `tags=[...]` and explicit return types or `response_model`.
- **Errors**: Raise `AppError(status_code, code, message)` from `app/core/exceptions.py` in services and dependencies instead of raw `HTTPException`, so errors serialize to `ErrorResponse`.
- **Shared dependencies**: Reuse `SessionDep`, `TokenDep`, `CurrentUser`, and `get_current_active_superuser` from `app/api/deps.py` using `Annotated[..., Depends(...)]`.
- **Database & Alembic**: Models live in `app/modules/<feature>/models.py`. Ensure new table models are imported before `SQLModel.metadata` is inspected in `app/alembic/env.py` before generating migrations.
- **Background tasks**: Define Taskiq tasks under `app/infrastructure/tasks/`, enqueue only after DB transactions commit, and add any new task module to the `worker` and `scheduler` commands in `../compose.yaml`.
- **Logging & Quality**: `print()` is forbidden by Ruff (`T201`); use `logging.getLogger(__name__)`. Manage packages with `uv` from `backend/` and run `uv run bash scripts/lint.sh` (`mypy`, `ty`, `ruff check`, `ruff format --check`) after changes.

## Available Skills

Activate the matching skills in `../.agents/skills/` when working on backend tasks:
- `fastapi` — official FastAPI best practices and modern patterns
- `outreacher-fastapi-modules` — adding/modifying `app/modules/*` endpoints, services, repositories, and `AppError`
- `outreacher-sqlmodel-alembic` — SQLModel tables, `Session` usage, and Alembic migrations
- `outreacher-taskiq-jobs` — Taskiq broker, worker/scheduler wiring, and post-commit task enqueueing
- `outreacher-backend-checks` — `uv`, `mypy`/`ty`/`ruff` checks, and `hey-api` OpenAPI sync with `frontend/`
