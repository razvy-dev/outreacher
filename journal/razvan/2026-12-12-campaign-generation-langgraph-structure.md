# Campaign generation LangGraph structure

- Contributor: razvan
- Task: User-directed LangGraph node/file structure for campaign generation; no technical task ID assigned.

## What changed and why
- Added a LangGraph workflow for the existing internationalization worker: campaign-copy localization runs first, followed by per-Short localization.
- Put each node in its own module under `backend/app/infrastructure/workflows/campaign_generation/nodes/`. Nodes call an injected generation-services interface and return state updates.
- Moved the generation input/output contracts into `backend/app/modules/campaign_internationalization/generation_schemas.py` so the graph state and service interface have shared typed contracts.
- Added `graph.py` as the composition point and typed shared state/service contracts in adjacent modules.
- The Short node preserves per-Short retry behavior: it catches individual failures, records their status through the service, and continues processing the other Shorts. Rendering remains in the Taskiq task after the graph returns.

## Files touched
- `backend/app/infrastructure/workflows/campaign_generation/` (new graph, state, service protocol, and two node modules)
- `backend/app/modules/campaign_internationalization/generation_schemas.py`
- `backend/app/infrastructure/tasks/campaign_internationalization.py`
- `journal/razvan/2026-12-12-campaign-generation-langgraph-structure.md`

## Architectural decisions
- The current repository had only the LangGraph dependency and no implementation. The first graph is attached to the existing campaign internationalization worker, keeping Taskiq responsible for durable dispatch/retry and LangGraph responsible for the copy-generation sequence.
- Nodes call an injected service interface; provider, MCP retrieval, database status updates, and rendering remain behind the worker's service adapter/task functions.

## Checks
- Python syntax compilation passed for the new workflow package and modified task.
- `git diff --check` passed.
- Ruff/mypy and runtime graph compilation could not run because the host virtualenv points to a missing interpreter and cannot be repaired under the read-only filesystem permissions. Docker Compose verification was blocked by denied Docker socket access.
- Startup `git fetch origin` was attempted as required but could not update `.git/FETCH_HEAD` because Git metadata is read-only.

## Limitations and follow-up
- No automated tests were added, per repository instructions.
- The graph currently models the two generation stages present in the internationalization worker. The broader research, approval, evaluation, revision, QA, and export stages in the technical spec remain future workflow nodes.
