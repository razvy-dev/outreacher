# Outreacher API

FastAPI backend with PostgreSQL, JWT authentication, password recovery, SQLModel, and Alembic migrations.

## Development

From the repository root, build and start the stack:

```console
docker compose up --build
```

Backend startup automatically synchronizes dependencies, applies pending migrations, and creates the configured initial superuser if it does not exist.

The API is available at `http://localhost:8000`, and its interactive documentation is at `http://localhost:8000/docs`.

## Architecture

Business code is grouped by feature under `app/modules/`:

```text
app/
├── api/                 # Shared FastAPI dependencies and router composition
├── core/                # Configuration, database, security, and shared errors
├── infrastructure/      # External adapters such as email delivery
├── modules/
│   ├── auth/            # Authentication and password recovery
│   ├── health/          # Health-check endpoint
│   └── users/           # User routes, service, repository, schemas, and model
└── alembic/             # Database migrations
```

Requests normally flow from `router.py` to `service.py`, then to `repository.py`
and the database model. API request and response contracts live in `schemas.py`.
When adding a table model, import it from `app/models.py` so Alembic includes it
in the shared SQLModel metadata.

Manage Python dependencies from this directory:

```console
uv add <package>
uv remove <package>
uv sync
```

Restart the backend container after changing dependencies so its isolated environment is synchronized.

## Database migrations

Create a migration after changing SQLModel models:

```console
docker compose run --rm backend uv run alembic revision --autogenerate -m "Describe the change"
```

Apply migrations and create the initial superuser manually without starting the API:

```console
docker compose run --rm backend bash scripts/prestart.sh
```

Commit generated migration files from `app/alembic/versions/`.

## Email

Password recovery and new-account emails use the rendered HTML templates in `app/email-templates/`. During development, Mailpit is available at `http://localhost:8025`.

Password-recovery email delivery is queued through Taskiq and Redis. The Compose
stack runs a dedicated worker and scheduler alongside the API. Task definitions
live in `app/infrastructure/tasks/`; enqueue jobs only after their related
database transaction has committed.

Inspect the background services locally with:

```console
docker compose logs -f worker scheduler
```
