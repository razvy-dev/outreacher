# 2026-12-13 — Country-level cultural risk & calendar fit guardrails

- **Contributor:** alex
- **Task:** Cultural risk detection & country-level calendar fit guardrails (Ideas 1 & 2; weather/regions out of scope).

## What changed and why

- Added `backend/app/modules/cultural_guardrails/` (`schemas.py`, `prompt_loader.py`, `calendar_adapter.py`, `calendar_service.py`, `cultural_service.py`) to separate domain logic, free holiday fetching (OpenHolidaysAPI with Nager.Date fallback), context classification gating, and confidence/freshness gating from LangGraph nodes.
- Added immutable versioned Markdown prompts:
  - `backend/app/infrastructure/ai/prompts/campaign_generation/cultural_risk/v1.0.md`
  - `backend/app/infrastructure/ai/prompts/campaign_generation/calendar_fit/v1.0.md`
- Integrated guardrails into existing active workflow nodes (`localize_campaign.py`, `localize_shorts.py`) and aligned `evaluate_draft.py` (N17) without creating new nodes, a second graph, or modifying `graph.py`.
- Updated `campaign_internationalization.py` Taskiq task to snapshot `campaign_start_date`/`campaign_end_date`, `ICP` (`AudienceSnapshot`), and `Brand.voice` prohibitions, inject confirmed prohibitions and calendar notes into generation, and persist `GuardrailBundle` and per-short `CulturalRiskAssessment` artifacts via `WorkflowPersistence`.
- Extended `campaign_internationalization` API (`schemas.py`, `service.py`, `router.py`) and `WorkflowPersistence.record_human_approval` to expose guardrail results and record exact-hash human approvals/overrides (`POST /campaign-internationalizations/{campaign_id}/countries/{country_code}/guardrails/review`).
- Regenerated the frontend OpenAPI client (`hey-api`) and added `CampaignGuardrailsPanel` to `campaign-internationalization-results.tsx`.
- Added `backend/scripts/eval_cultural_calendar_guardrails.py` supporting `--dry-run` and `--live`.

## Architectural decisions raised and resolved

1. Country-level only (no sub-national region schema/migration).
2. Artifact & approval persistence enabled via `WorkflowPersistence` (`ce12a9f4b670`).
3. Free calendar source: OpenHolidaysAPI (public + school holidays) with Nager.Date fallback and explicit `unknown` when unavailable.
4. `graph.py` left untouched; integration performed strictly inside existing nodes.

## Checks run

- `uv run mypy` on all 20 touched/new backend files — passed (0 errors).
- `uv run ty check` on touched/new backend files — passed (0 diagnostics).
- `uv run ruff check` on touched/new backend files and eval script — passed.
- `uv run python scripts/eval_cultural_calendar_guardrails.py --dry-run` — passed (verified `confirmed_risk` vs `needs_review` for low-confidence/negation, `sensitive_conflict` vs `potentially_favorable`, `partial_country` scope, and `alternative_windows`).
- `cd frontend && npm run lint` (`eslint`) and `npx tsc --noEmit` — passed.
- `git diff --check` — passed; `graph.py` untouched.

## Limitations and handoffs

- `frontend` `npm run build` could not complete inside the sandbox (Google Fonts network fetch & Turbopack loopback TCP blocked); run `npm run build` outside the sandbox to verify full Next.js production bundle.
- Live OpenHolidaysAPI/LLM execution (`--live`) and end-to-end Taskiq/DB runtime execution were not run in the network-isolated sandbox (and Alembic migration `ce12a9f4b670` must be applied in the target DB).
- Weather feasibility (Idea 3) and sub-national regions remain out of scope for future follow-up.
