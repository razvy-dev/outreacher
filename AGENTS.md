# Contributor Agent Instructions

These instructions apply to every coding agent working in this repository. Keep startup cheap: read only the files the task actually touches. Do not read every spec, journal or other branch before starting.

## Git and safety rules

- Do not use destructive actions: no `git reset --hard`, `git checkout` to discard work, forced updates, deleting branches, deleting untracked work, or broad filesystem deletion.
- Preserve existing user and contributor changes. Never overwrite unrelated edits.
- Commit, merge or push only when the task owner asks for it.

## Validation and tests

Do not write automated tests for implementation tasks. Use existing checks and manual verification (Playwright for UI behavior).

## LangGraph campaign nodes

These rules apply to work under `backend/app/infrastructure/workflows/`.

- Put each node in its own module. A node is a thin orchestration function: read its typed state, call domain/provider services, persist its result, and return small typed state updates. Keep business rules, database queries, provider SDK logic, FFmpeg commands and reusable algorithms in separately named services/adapters, not in node bodies.
- Persist validated AI outputs and node attempts in PostgreSQL before a dependent node consumes them. Store media bytes only in private asset storage, referenced by asset ID/checksum. Never store secrets or the only copy of a result in graph state/logs. Human approvals are separate authorized records; nodes cannot create approvals.
- Graph state carries compact typed values and artifact IDs, not audit history.
- Taskiq handles durable jobs, retries and cancellation; LangGraph handles within-run node flow. A child-country failure must not cancel sibling countries.
- Store prompts as versioned Markdown files under `backend/app/infrastructure/ai/prompts/<workflow>/<node>/v<major>.<minor>.md`, loaded through the prompt service. A prompt edit creates a new version file; keep secrets and tenant data out of prompts.

## Smoke runs

Scripts under `backend/scripts/` run one node or a graph slice against a fixture (`--dry-run` for contract checks, `--live` for real providers). For video changes, a successful smoke run produces a playable MP4.

## Journal (optional, short)

For larger changes, a short note in `journal/<name>/YYYY-MM-DD-<task>.md` with what changed, files touched and known limitations is welcome. Not required for small fixes.
