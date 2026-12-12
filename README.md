# Outreacher

Outreacher is a monorepo containing a Next.js frontend and a FastAPI backend backed by PostgreSQL.

## Projects

- `frontend/` — Next.js, React, TypeScript, and Tailwind CSS.
- `backend/` — FastAPI, SQLModel, Alembic, JWT authentication, and email workflows.
- `compose.yaml` — local orchestration for the frontend, backend, PostgreSQL, and Mailpit.

Each project owns its dependencies and environment configuration. Frontend packages are managed from `frontend/` with npm, while backend packages are managed from `backend/` with uv.

## Run locally

```console
docker compose up --build
```

Backend startup synchronizes Python dependencies, applies pending migrations, creates the configured initial superuser when needed, and starts the API.

## Local services

- Frontend: http://localhost:3000
- API: http://localhost:8000
- API documentation: http://localhost:8000/docs
- Mailpit: http://localhost:8025
- PostgreSQL: `localhost:5432`
