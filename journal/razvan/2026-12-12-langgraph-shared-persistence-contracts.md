# 2026-12-12 — LangGraph shared persistence contracts

- **Contributor:** razvan
- **Task:** T01/T03 workflow foundation handoff for campaign-generation nodes.

## What changed and why

- Added immutable run snapshots, versioned node artifacts, stage attempts, exact-hash human approvals, idempotent Taskiq outbox records, budget ledger entries, and queryable artifact-evidence links.
- Added typed artifact/evidence/error envelopes, persistence methods and the shared graph-state keys needed for node outputs, artifact IDs, budgets and safe stage errors.
- Added source/target country and language context to the country-generation input so nodes do not have to infer market scope from display names.
- Kept node implementations and shared graph composition out of this change; these contracts unblock the separately owned node work.

## Files touched

- `backend/app/infrastructure/workflows/campaign_generation/{artifacts.py,models.py,persistence.py,state.py}`
- `backend/app/alembic/versions/ce12a9f4b670_add_campaign_workflow_artifacts.py`
- `backend/app/alembic/env.py`
- `backend/app/modules/campaign_internationalization/generation_schemas.py`
- `backend/app/infrastructure/tasks/campaign_internationalization.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/research_contracts.py`

## Architectural decisions

- Run snapshots and node results share a workflow run/artifact lineage, with artifacts immutable and reusable by matching input/output hashes.
- Approval records bind the exact artifact hash and user identity; the persistence method checks organization ownership. Strategy approval binds N12, while final review binds the rendered/fixed output artifact (N21 or N24).
- Source evidence is retained in artifact payload references and a queryable artifact-evidence link table. Media remains in private asset storage and is referenced by asset IDs/checksums.
- The run/outbox/budget records provide the storage boundary for T03; outbox dispatch, atomic lease/budget enforcement, and worker resume logic remain follow-up implementation.

## Checks

- `PYTHONPYCACHEPREFIX=/tmp/campaign-pycache python -m py_compile ...` on the changed Python modules — passed.
- `git diff --check` — passed.
- Alembic migration execution was not run because Alembic is unavailable in the host Python environment. No automated tests were added or run.
- Startup `git fetch origin` was attempted and could not write `.git/FETCH_HEAD` because Git metadata is read-only.

## Limitations and handoffs

- The new migration is not applied to the local database. Node work may begin against these models/contracts; graph wiring remains with Razvan after node branches merge.
- `target_language_code` is optional until a user-selected language is represented in campaign intake; downstream nodes must preserve unknown status when absent.
- Alex and Sebi retain their own node assignments. This change only supplies shared contracts and persistence foundations.
