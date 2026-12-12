---
name: outreacher-taskiq-jobs
description: >-
  Taskiq + Redis background worker and scheduler workflow for Outreacher. Use
  when adding background tasks, scheduled jobs, email delivery jobs, or
  modifying worker/scheduler setup in backend/app/infrastructure/tasks/ and
  compose.yaml.
---

# Outreacher Taskiq Background Jobs

Background processing and scheduled jobs use `taskiq`, `taskiq-redis` (`ListQueueBroker`), and `taskiq-fastapi`, backed by Redis (`settings.REDIS_URL`).

## Existing Setup

- `backend/app/infrastructure/tasks/broker.py`:
  - Defines `broker = ListQueueBroker(settings.REDIS_URL, socket_timeout=None, socket_connect_timeout=5).with_middlewares(SmartRetryMiddleware(...))` (`socket_timeout=None` avoids timeout spam while `BRPOP` waits on an empty queue).
  - Calls `init(broker, "app.main:app")` from `taskiq_fastapi`.
  - Defines `scheduler = TaskiqScheduler(broker=broker, sources=[LabelScheduleSource(broker)])`.
- `backend/app/infrastructure/tasks/email.py`:
  - Decorates tasks with `@broker.task(task_name="...", retry_on_error=True)`.
  - Exposes an async `enqueue_*` helper that awaits `task.kiq(...)`.

## Adding a New Task or Task Module

1. Place task definitions under `backend/app/infrastructure/tasks/<domain>.py` (or import them from a single module list).
2. Name tasks explicitly with `@broker.task(task_name="<domain>.<action>", retry_on_error=True)` and keep task arguments JSON-serializable primitives/strings (avoid passing SQLModel `Session` or ORM instances).
3. **Register the module in `compose.yaml`**:
   - In `compose.yaml`, both the `worker` and `scheduler` services explicitly list task modules on the CLI:
     `uv run taskiq worker app.infrastructure.tasks.broker:broker app.infrastructure.tasks.email`
   - Whenever you create a new module under `app/infrastructure/tasks/`, add it to **both** the `worker` and `scheduler` commands in `compose.yaml` (or re-export/import it in a module already passed to both) so the worker discovers the task.
4. **Post-commit enqueueing**:
   - Always commit database changes (`repository.save(...)`) *before* calling `await enqueue_*(...)` so workers never read uncommitted rows.
   - Service methods and FastAPI endpoints that call `.kiq(...)` must be `async def`.
5. For scheduled tasks using `LabelScheduleSource`, attach `schedule=[{"cron": "..."}]` (or interval labels) in `@broker.task(...)`.

## Verification

- Run `uv run bash scripts/lint.sh` in `backend/` to verify types (`mypy`, `ty`) and Ruff rules.
- When running the Compose stack, inspect worker and scheduler startup logs to verify the task name is registered:
  ```bash
  docker compose logs -f worker scheduler
  ```
