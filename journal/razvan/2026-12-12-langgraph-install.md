# LangGraph dependency install

- Contributor: razvan
- Task: user-requested installation of `langgraph` (no spec task ID)

## What changed and why

Added `langgraph` to backend dependencies so LangGraph-based agent workflows can be built. No code changes yet.

## Files touched

- `backend/pyproject.toml` — added `langgraph>=1.3.3`
- `backend/uv.lock` — regenerated via `uv add langgraph --no-sync`

## Architectural decisions

None. Adding a dependency only; no schema, module boundary, persistence, or provider contract changes.

## Checks run

- `uv add langgraph --no-sync` from `backend/` (resolved 122 packages).
- Local `uv sync` was not possible: `backend/.venv` is root-owned (Docker-created), so the lockfile was updated with `--no-sync` and container volumes resynced instead.
- Restarted `backend`, `worker`, and `scheduler` containers; each runs `uv sync --locked` on start.
- Verified `import langgraph` succeeds inside both `backend` and `worker` containers.

## Limitations / follow-ups

- `langgraph` is installed but not yet used by any module; consumers still need to be written.
- Host-side `backend/.venv` remains stale until recreated (root-owned); use `docker compose exec` for local verification.
