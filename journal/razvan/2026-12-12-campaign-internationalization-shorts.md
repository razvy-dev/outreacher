# Internationalize every campaign Short

- Contributor: razvan
- Task: User-directed follow-up to campaign internationalization (no technical task ID). The task owner explicitly assigned this work to Razvan; the UI portion crosses the task-file UI/results ownership assigned to Sebi.

## What changed
- Country generation now loads every Short on the source campaign and renders an individual localized video for each one. The localized short title and spoken script are generated from its transcript; when the transcript is unavailable, the source title and localized campaign copy are used as fallback context.
- Added durable per-source-Short/per-country generation records with independent status, localized title/script/rationale, output asset, and error code. A country job continues processing later Shorts after an individual Short fails; retries skip ready outputs.
- Internationalized child campaigns inherit the source campaign's schedule dates.
- Results responses now include each source Short's date and its localized output. The child campaign page reuses the source campaign planner in read-only mode, with market tabs and localized Shorts on the same calendar dates. Source notes/tasks remain visible. Campaign copy and per-Short scripts/rationales are available in the results view.
- Regenerated the hey-api client from the application OpenAPI schema.

## Files touched
- `backend/app/modules/campaign_internationalization/models.py`
- `backend/app/modules/campaign_internationalization/repository.py`
- `backend/app/modules/campaign_internationalization/schemas.py`
- `backend/app/modules/campaign_internationalization/service.py`
- `backend/app/infrastructure/tasks/campaign_internationalization.py`
- `backend/app/alembic/env.py`
- `backend/app/alembic/versions/8d4a2f6c1b90_add_campaign_short_generations.py`
- `frontend/src/components/campaigns/campaign-calendar.tsx`
- `frontend/src/components/campaigns/campaign-internationalization-results.tsx`
- `frontend/src/components/campaigns/campaign-wizard.tsx`
- `frontend/src/hooks/use-campaign-internationalization.ts`
- `frontend/src/hooks/use-campaign-plan.ts`
- `frontend/src/lib/api/generated/` (regenerated)
- `journal/razvan/2026-12-12-campaign-internationalization-shorts.md`

## Architectural decisions
- Added a normalized `campaign_short_generation` table keyed by internationalized campaign, country, and source Short. This preserves independent status and retry behavior for every rendered Short and avoids storing the results as an opaque JSON blob.
- Extended the existing country results response with nested Short results; generated frontend contracts were synchronized from OpenAPI.
- User directed Razvan to own the UI/results handoff for this request. No contributor task-file ownership changes were made.

## Checks
- Frontend `npx tsc --noEmit` and ESLint for touched frontend files passed.
- Backend Ruff checks and format checks passed; `ty check` passed.
- Mypy passed for the changed modules with imported-file diagnostics silenced. The normal invocation traversed AI provider modules and reported 24 pre-existing errors there.
- Alembic reported the new revision as the single head; `alembic upgrade head --sql` generated the full migration SQL successfully without connecting to a database.
- Exported application OpenAPI and regenerated the frontend API client.
- `git diff --check` passed.
- `npm run build` remains blocked by a Turbopack panic while creating a process/binding a port (`Operation not permitted`). No browser flow or live database migration was run.

## Limitations and follow-up
- If a Short has no transcript, generation uses its title plus the localized campaign copy as fallback context rather than speech-specific source text.
- Each job reads the source campaign's current Shorts when the worker starts; internationalization does not snapshot the source Short list at submission time.
- A source campaign with no Shorts fails country generation with `source_campaign_shorts_missing`.
- No live database migration was applied in this environment.
- Existing uncommitted migration and journal changes were preserved.
