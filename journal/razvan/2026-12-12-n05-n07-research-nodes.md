# 2026-12-12 — N05–N07 campaign evidence nodes

- **Contributor:** razvan (delegated N05–N07 implementation)
- **Task IDs:** campaign-generation roadmap N05, N06, N07; supporting T01/T03/T05/T17 contracts.

## What changed and why

- Added N05 organization knowledge retrieval, N06 bounded research planning, and N07 market evidence nodes. Each calls an injected typed service, persists a validated artifact/attempt, and returns partial `node_outputs` and `workflow_artifact_ids` updates. The nodes do not edit or wire `graph.py`.
- Added typed request/result contracts and shared node persistence helpers. Added atomic persistence budget reservations: N05 model calls, N06 one model call plus a conservative token ceiling, and N07 query/fetch limits. External failures preserve a failed attempt and, when persistence remains available, a separate explicit unknown/unavailable artifact for dependent nodes.
- Added the immutable `campaign_generation.plan_research` v1.0 prompt. N06 loads it through the shared prompt loader and makes one bounded provider call.
- Added a service adapter using organization-scoped knowledge retrieval and the existing permitted Wikipedia source service. It reuses active owner authorization, retains actual source record IDs/provenance, and does not accept model-generated URLs.
- Added a `sanitized-demo` dry-run/live script for one node or the bounded N05–N07 slice.

## Files touched

- `backend/app/infrastructure/workflows/campaign_generation/nodes/evidence_contracts.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/evidence_node_support.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/retrieve_org_knowledge.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/plan_research.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/research_market_evidence.py`
- `backend/app/infrastructure/workflows/campaign_generation/nodes/evidence_services.py`
- `backend/app/infrastructure/ai/prompts/campaign_generation/plan_research/v1.0.md`
- `backend/scripts/run_campaign_evidence.py`
- `journal/razvan/2026-12-12-n05-n07-research-nodes.md`

## Architectural decisions and status

- Kept node factories separate from graph composition and delegated persistence, prompt loading, and reducer ownership to the shared workflow contracts.
- Wikipedia is the only currently configured permitted research provider. Its language-wiki results have no country scope, so N07 keeps them as language-proxy evidence and returns `unknown` for country-specific market claims. It marks paid creative examples and current platform policy unknown rather than inferring them from Wikipedia.
- When no target language is explicitly selected, N07 returns unknown without querying a guessed language edition.
- Budget entries are reserved before provider calls and settled from measured usage where available. Provider-call failures consume the reservation conservatively; reservation races before dispatch release it.

## Checks

- `python -m py_compile` on the seven touched Python files — passed.
- Manual trailing-whitespace scan across all nine touched files — passed. `git diff --check` also returned clean for tracked changes.
- Attempted `python -m scripts.run_campaign_evidence --dry-run --fixture sanitized-demo` — blocked at import because the host Python environment lacks `sqlmodel`.
- Attempted `uv run ruff check` — blocked because the project `.venv` points to missing `/usr/local/bin/python3`; UV could not update the read-only workspace virtualenv. No live provider calls were made.
- Startup `git fetch origin` — blocked because `.git/FETCH_HEAD` is read-only.

## Limitations and handoffs

- The live script requires an explicitly selected organization, campaign, generation, and configured provider. Live retrieval/render/provider behavior remains unverified in this environment.
- Wikipedia cannot substantiate paid-ad examples, platform policies, demographic measurements, or country-scoped market claims. Add another permitted provider behind the same typed service boundary before claiming those areas are researched.
- N05 organization knowledge search currently returns organization-scoped passages, with freshness warnings; the existing index does not expose country-specific passage filtering.
- Hand off these node factories and service adapter to Razvan for composition after the other node branches merge. Do not edit the shared graph from this slice.
