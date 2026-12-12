# 2026-12-12 — N08–N12 campaign research nodes

- **Contributor:** razvan (delegated N08–N12 implementation)
- **Task IDs:** campaign-generation roadmap N08, N09, N10, N11, N12.

## What changed and why

- Added five thin node factories with typed input/output validation, persisted attempts and artifacts, explicit unknown/unavailable outcomes, and partial state map updates for reducer-backed workflow state.
- Added `CampaignResearchServices` and a concrete bounded adapter. N08 reuses the existing interest taxonomy/matching service; N08, N10, and N12 use the configured structured-output AI client when evidence supports a call. Calls reserve/settle the shared model-call and token budgets, use fixed low-temperature settings and bounded output/timeouts, and persist provider/model/usage metadata.
- Added immutable versioned prompts and a confined prompt loader returning prompt ID/version/content/SHA-256. Prompt content is checked and hashed before each node attempt.
- Added the N08–N12 dry-run/live CLI and sanitized fixture. Live selection requires explicit run, organization, and owner IDs and validates the persisted run scope and lease.
- N09 returns insufficient evidence unless actual records are explicitly typed as competitor creatives. N11 returns unverified with warnings until a configured official versioned placement rules dataset exists. The typed placement result reuses shared `NormalizedBox` and carries optional safe-zone, rule-set version, aspect ratio, and duration bounds for downstream checks; those remain unset while unverified.

## Files touched

- `backend/app/infrastructure/ai/prompts/__init__.py`
- `backend/app/infrastructure/ai/prompts/document.py`
- `backend/app/infrastructure/ai/prompts/loader.py`
- `backend/app/infrastructure/ai/prompts/campaign_generation/map_audience_and_interests/v1.0.md`
- `backend/app/infrastructure/ai/prompts/campaign_generation/map_audience_and_interests/v1.1.md`
- `backend/app/infrastructure/ai/prompts/campaign_generation/assess_competitors_and_conventions/v1.0.md`
- `backend/app/infrastructure/ai/prompts/campaign_generation/assess_consumer_and_offer_fit/v1.0.md`
- `backend/app/infrastructure/ai/prompts/campaign_generation/synthesize_strategy/v1.0.md`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/research_contracts.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/research_node_runtime.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/map_audience_and_interests.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/assess_competitors_and_conventions.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/assess_consumer_and_offer_fit.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/verify_placement_constraints.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/synthesize_strategy.py`
- `backend/app/infrastructure/workflows/campaign_generation/research_service_adapter.py`
- `backend/scripts/campaign_research_node.py`
- `backend/scripts/fixtures/campaign-research-smoke-v1.json`

## Architectural decisions and status

- Kept graph composition, shared state, persistence implementation, schema, and migrations untouched. The node factories return partial reducer-backed maps; Razvan owns graph wiring.
- Root requested the typed optional N11 placement fields for N16/N22 interoperability. The shared `NormalizedBox` is reused. The concrete adapter emits no dimensions because official source rules are not configured.
- Prompt loader is shared infrastructure under `infrastructure/ai/prompts`; it confines reads to that package and checks immutable file metadata/hash.

## Checks

- Scoped Ruff check — passed.
- Scoped Ruff format check — passed.
- Scoped MyPy with `--follow-imports=silent` — passed for 12 source files.
- `py_compile` — passed for prompt package, node modules, adapter, and CLI.
- CLI `--help` — passed; confirms required dry-run/live and explicit selection flags.
- `git diff --check` — passed.
- Live fixture run was not executed: this environment has no explicitly provisioned workflow run/organization/user matching the fixture. No external provider call was made.
- Startup `git fetch origin` — blocked because `.git/FETCH_HEAD` is read-only.

## Limitations and handoffs

- There are no permitted competitor-creative examples or official platform placement rules in current services; N09/N11 correctly remain insufficient/unverified. Country-specific offer fit remains unknown without target-country market evidence.
- The CLI requires a persisted run in the selected tenant and configured provider/service. Prompt/model behavior and PostgreSQL artifact persistence were not exercised end-to-end here.
- Hand off the five node factories and service adapter to Razvan for graph composition and full run verification after integration. No T11/UI or Alex/Sebi task files were edited.
