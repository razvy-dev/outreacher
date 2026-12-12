# 2026-12-12 — T03 durable country-generation dispatch

- **Contributor:** razvan
- **Task:** T03 supporting slice — durable outbox delivery, idempotent country jobs, bounded fan-out and deletion checks.

## What changed and why

- Country generation requests now commit idempotent outbox rows before any Taskiq wakeup. A scheduled dispatcher retries after Redis/dispatch failures and only puts a bounded number of country jobs in flight.
- Workers atomically claim outbox deliveries, ignore duplicate messages, persist bounded retry state in PostgreSQL, and recheck campaign/organization scope before rendering and publishing assets.
- Worker process and async-task concurrency are bounded; each market remains an independent job, and an outbox insert failure for one country does not stop sibling countries from being queued.
- Campaign hard deletion purges that campaign's workflow/outbox records in FK order in the same database transaction. The outbox row is marked cancelled before removal.

## Files touched

- `backend/app/infrastructure/tasks/campaign_outbox.py` (new)
- `backend/app/infrastructure/tasks/campaign_internationalization.py`
- `backend/app/modules/campaign_internationalization/service.py`
- `backend/app/modules/campaign/service.py`
- `backend/app/core/config.py`
- `compose.yaml`
- `journal/razvan/2026-12-12-t03-country-outbox.md`

## Architectural decisions

- PostgreSQL outbox state is authoritative; Taskiq/Redis is the delivery transport. A one-minute `LabelScheduleSource` task recovers pending or expired claims, while request-time wakeups reduce normal dispatch latency.
- Defaults bound global active country jobs to 3, worker subprocesses to 3 and async work per process to 1. Outbox attempts default to 4, with backoff and a 1-hour processing lease.
- Hard campaign deletion removes its workflow audit records because the current tables use restrictive foreign keys. This is tenant-scoped to the requested campaign; organization deletion stays on its existing soft-delete path.

## Checks

- Targeted Ruff check and format check for the touched Python modules — passed.
- `PYTHONPYCACHEPREFIX=/tmp/campaign-pycache python -m py_compile ...` — passed.
- `git diff --check` — passed.
- Mypy could not run because the checked-in backend virtualenv points to the unavailable `/app/.venv/bin/python`. No automated tests were added or run.
- Startup `git fetch origin` was attempted and could not write `.git/FETCH_HEAD` because Git metadata is read-only.

## Limitations and handoffs

- The current country task still combines evidence/copy and media rendering. The global country cap limits concurrent renders to 3, but a separate render-only queue/concurrency pool is not implemented in this slice.
- A worker that dies while processing is recovered after its lease expires. T10 should still exercise cancellation/deletion races with a live worker; the final campaign/organization recheck reduces late publication risk but does not replace those race checks.
- Workflow history is intentionally removed when its campaign is hard-deleted; retain/export requirements would need a different deletion contract.
