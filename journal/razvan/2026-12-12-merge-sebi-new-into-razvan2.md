# Merge conflict resolution: origin/sebi-new into razvan2

- Contributor: razvan
- Task: merge conflict resolution (not a task-file task)
- Date: 2026-12-12

## What changed and why

Resolved the in-progress merge of `origin/sebi-new` into `razvan2` (24 conflicted
files), keeping all features from both branches. The merge is staged but not
committed; Razvan concludes it with `git commit`.

### Backend

- `alembic/env.py`, `api/router.py`: kept both sides' additions — razvan2's
  `research` module (RawPayload/SourceRecord) and sebi-new's `product`, `search`,
  `short` modules are all imported and registered.
- `brand/schemas.py`, `brand/service.py`: took sebi-new's refactor
  (`BrandFields` base, `BrandCreate.organization_id` optional,
  `OrganizationService.resolve_for_user`). razvan2's side referenced an undefined
  `organization_id` and was superseded.
- `country/router.py`: kept sebi-new's new
  `GET /countries/{alpha2_code}/default-language` endpoint.
- `country/service.py`, `language/service.py`: took sebi-new's multi-line
  formatting (matches ruff format).
- `organization/repository.py`, `organization/router.py`: took sebi-new's
  additions (`OrganizationLanguage` helpers, `get_active_for_user`,
  `GET /organizations/me`).
- `organization_profile/router.py`: took sebi-new's version — removes the
  duplicate `_to_public` definition present in razvan2 and adds the
  `CurrentOrganization`-based create endpoint import.

### Merge-induced semantic fix (flag to Razvan)

- `organization_knowledge/service.py` referenced `product.venue_latitude` /
  `venue_longitude`, but sebi-new's migration `1ed0daa19ca4` replaced those
  columns with `venue_address`. Updated the knowledge source payload to emit
  `venue_address` instead. This was required to make mypy pass for merged code.

### Alembic heads (flag to Razvan)

- The merge produced two heads: razvan2's `110ddd116f0f` (research tables) and
  sebi-new's `c7a3e9d1b6f4` (short transcript). Added merge migration
  `68792857d874_merge_razvan2_research_and_sebi_.py` (empty upgrade/downgrade,
  following the existing `81eaf5fd8c15` pattern). `alembic heads` now reports a
  single head.

### Frontend

- Campaign creation: took sebi-new's 4-step `CampaignWizard` (details, source,
  schedule, calendar) over razvan2's simpler 2-step page — the wizard is a
  superset and is what `[campaignId]/page.tsx` uses.
- `dashboard/page.tsx`: took sebi-new's version with the Add product link.
- `sidebar.tsx`: **merged both features** — sebi-new's `CampaignsMenu` dropdown
  (lists saved campaigns) AND razvan2's Influencers nav link are both kept.
- `top-bar.tsx`: took sebi-new's `SearchBox` (Meilisearch) over razvan2's static
  input.
- `dashboard-shell.tsx`: `overflow-clip` (sebi-new).
- `organization-settings.tsx`, `organization-form.tsx`: took sebi-new's
  additional-languages feature (multi-select, `additional_language_codes`,
  country default language auto-pick) while keeping razvan2's multi-line JSX
  formatting per the frontend formatting rules.
- `brand-form.tsx`: took sebi-new's `FilePickerButton` component usage.
- `src/lib/api/generated/*` (5 files): not hand-merged — regenerated with
  `OPENAPI_INPUT=/tmp/openapi.json npm run api:generate` from the merged
  backend's exported OpenAPI schema (62 paths).

## Files touched

All 24 conflicted files plus:
- `backend/app/modules/organization_knowledge/service.py` (venue fix)
- `backend/app/alembic/versions/68792857d874_merge_razvan2_research_and_sebi_.py` (new)
- `frontend/src/lib/api/generated/*` (regenerated)

## Architectural decisions raised to Razvan

1. `venue_latitude`/`venue_longitude` replaced by `venue_address` in the
   knowledge-index payload, following sebi-new's migration. Status: resolved in
   the merge, flagged here.
2. New alembic merge migration `68792857d874` unifying research + shorts heads.
   Status: created, needs review.
3. Campaign creation UX: razvan2's standalone 2-step form was dropped in favor
   of sebi-new's wizard (superset). Status: needs product confirmation.

## Checks run

- Backend imports: `uv run python -c "from app.main import app"` — OK.
- `uv run alembic heads` — single head `68792857d874`.
- mypy: 24 remaining errors, all pre-existing in `infrastructure/ai/messages/*`
  (identical on both branches, commit d16000a); the 2 merge-induced venue errors
  are fixed (was 26).
- ruff check/format: remaining errors are pre-existing on the merge-base
  (verified against f8586ad worktree); the one merge-induced issue in
  `api/router.py` import order was fixed, and `country/router.py` formatted.
- ty: 21 diagnostics, all in pre-existing files (alembic seeders, ai/messages,
  creators/models) — none in conflict-resolved files.
- Frontend: `npm run lint` — clean; `npm run build` — full TypeScript compile
  and static generation pass, all routes present.

## Known limitations / follow-ups

- Pre-existing lint/type debt in `infrastructure/ai/messages/*`, alembic seeders
  and a few other files remains untouched (out of scope; exists on both
  branches).
- `alembic upgrade head` was not run against a live database (no local db
  reachable outside docker); run migrations in the compose environment before
  testing the app end-to-end.
- The frontend build compiles, but no browser/Playwright flow was run.
- Merge is staged, not committed.
