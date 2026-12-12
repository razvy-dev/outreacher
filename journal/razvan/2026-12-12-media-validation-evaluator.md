# Razvan — media validation evaluator

- **Contributor:** razvan
- **Task:** N16/N22 evaluator script
- **Changed:** Added `backend/scripts/evaluate_campaign_media_validation.py` with fake-service dry-run invoking the N16/N22 node factories and in-memory persistence; live mode requires explicit run and organization UUIDs, checks organization ownership, loads persisted artifacts, then invokes the real validation service and persists node artifacts. Output reports run/scope, schema/service versions, elapsed time, input/output artifact IDs, QA findings and sanitized errors.
- **Files touched:** `backend/scripts/evaluate_campaign_media_validation.py`; this journal entry.
- **Architecture decisions:** No shared contract, schema, or service changes.
- **Checks:** Ruff check and format check passed; `py_compile` passed; `git diff --check` passed. Dry-run execution attempted, but the available host Python lacks `sqlmodel` (`ModuleNotFoundError`), so runtime output could not be verified in this environment. No live run was attempted.
- **Limitations / handoff:** Install/use the backend runtime environment and run `uv run python -m scripts.evaluate_campaign_media_validation --dry-run`. Live mode requires an existing persisted run and its matching organization UUID. No automated tests were added.
