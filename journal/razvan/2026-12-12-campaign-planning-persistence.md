# Campaign planning persistence

- Contributor: `razvan`
- Task: user-requested end-to-end saving for campaign schedule data, calendar notes/tasks, and uploaded shorts; no spec task ID was assigned.

## What changed and why

- Added `campaign.start_date` and `campaign.end_date` plus the `ck_campaign_date_range` database constraint. These are mutable campaign metadata rather than part of the immutable `campaign_input_version` history.
- Added the `campaign_day` feature module with organization-scoped CRUD routes under `/campaigns/{campaign_id}/day-items/`. It stores mutable note and task rows in `campaign_day_item`, validates that days fall inside the saved schedule when a schedule exists, and rejects completion state on notes.
- Wired the calendar UI so notes and tasks are created, edited, checked off, and deleted through the API instead of local React state.
- Wired calendar video uploads to the existing `short` module instead of adding duplicate video storage. The upload flow creates the asset/short through `POST /shorts/`, stores the calendar day at noon UTC, and reuses the existing transcription/processing pipeline.
- Wired the schedule step so saving dates PATCHes the campaign before opening the calendar.
- Regenerated the frontend API client.

## Files touched

- `backend/app/modules/campaign/models.py` (schedule fields/constraint only; the file also contains concurrent internationalization/product work)
- `backend/app/modules/campaign/schemas.py`
- `backend/app/modules/campaign/service.py`
- `backend/app/modules/campaign_day/` (new module: enums, models, repository, service, schemas, router)
- `backend/app/api/router.py`
- `backend/app/alembic/env.py`
- `backend/app/alembic/versions/d4e8f2a6c910_add_campaign_schedule_day_items.py`
- `frontend/src/hooks/use-campaign-plan.ts`
- `frontend/src/components/campaigns/campaign-calendar.tsx`
- `frontend/src/components/campaigns/campaign-form.tsx`
- `frontend/src/components/campaigns/campaign-wizard.tsx`
- `frontend/src/app/(protected)/dashboard/campaigns/[campaignId]/page.tsx`
- `frontend/src/lib/api/generated/`
- `output/playwright/persistence-test.mp4` (manual verification fixture)

## Architectural decisions

- Schedule dates are campaign-level mutable metadata. Changing them does not create a new input version because they do not revise the original source campaign input.
- Notes/tasks are separate mutable planning records, not input versions and not shorts. This keeps the original-input history immutable while allowing ordinary planning edits.
- Shorts remain in the existing `short`/asset pipeline. No duplicate campaign-calendar video table was added.
- No seeders were added. This feature introduces user-owned rows only; it has no reference data that needs seeding.
- Status: implemented for the user-requested workflow; Razvan should review the mutable-metadata versus immutable-input boundary if the formal T11 intake contract later requires a different split.

## Checks and Playwright verification

- Targeted backend checks in Docker passed: `mypy app/modules/campaign app/modules/campaign_day` (14 files), `ty check`, `ruff check`, and `ruff format --check` for the touched campaign/day/Alembic/router files.
- Frontend `npx tsc --noEmit` and targeted `npx eslint` passed.
- `git diff --check` passed.
- Full `bash scripts/lint.sh` still fails before those checks on 24 pre-existing mypy errors in `app/infrastructure/ai/messages/*`; those files were not touched.
- Alembic migration `d4e8f2a6c910` was applied locally. After the later migration chain was completed, the local database reached head `71bc8a4d5e20` and `campaign_day_item` exists.
- Browser flow verified with Playwright as `admin@example.com` on campaign `81583ea8-c6d7-4049-af05-53de201bd389` (`Browser persistence campaign`):
  - schedule `2026-12-15` to `2026-12-18` persisted after reload;
  - note `Launch-day browser note` persisted;
  - task `Approve launch short` persisted with `done=true`;
  - `persistence-test.mp4` was uploaded into the calendar, created a `short` row dated `2026-12-15 12:00:00`, and its asset reached `ready`.
- PostgreSQL verification confirmed the two campaigns' saved dates, the note/task rows, and the short/asset row.

## Limitations and follow-ups

- No automated tests were written, per repository instructions.
- The sample video has no audible speech, so the verified transcript text is empty even though processing reached `ready`.
- Day-item dates are immutable after creation in the API; the UI removes/recreates items rather than moving them between days.
- Concurrent campaign internationalization and product-edit work exists in the same working tree and is documented in separate journal entries; this entry does not claim ownership of that work.
