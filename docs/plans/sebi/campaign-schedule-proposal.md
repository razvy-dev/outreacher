# Proposal for Razvan — campaign schedule fields

- From: sebi (2026-12-12)
- Status: proposed, awaiting decision. Nothing implemented in backend.
- Context: the new-campaign wizard (`journal/sebi/2026-12-12-campaign-persistence.md`) saves every field the campaign API stores. Start/end dates and the calendar's per-day items have no backend field, so they are lost on reload.

## Part 1 — dates (small, recommended)
Add to `campaign` (not to `campaign_input_version`):
- `start_date: date | null`
- `end_date: date | null`
- `CheckConstraint(end_date IS NULL OR start_date IS NULL OR end_date >= start_date)`

Why on `campaign`, not the input version: the schedule is planning data, not a run input. Editing it should not append a new immutable input version (which would invalidate runs per the technical spec).

API: add both as optional fields to `CampaignCreate`, `CampaignUpdate` and `CampaignPublic`. Validate `end >= start` in the service (422 `invalid_campaign_dates`). Nullable so existing campaigns and API clients keep working. One Alembic migration on top of the current head.

Frontend impact (sebi): wizard step 3 sends/reads the dates; no other change.

## Part 2 — day plan (optional, larger)
New table `campaign_day_item`: `id`, `campaign_id` (FK, ON DELETE CASCADE), `day` (date), `kind` (`note` | `task` | `file`), `text` (nullable), `done` (bool, tasks), `asset_id` (nullable FK to `asset`, for files), `created_at`. CRUD under `/campaigns/{id}/days/{day}/items`. Needs a decision on whether it is in scope for the MVP.

## Decisions needed
1. Dates on `campaign` (recommended) or on the input version?
2. Is Part 2 in scope now, or keep notes/tasks/files per day local for the demo?
3. Who implements the backend: alex (owns the campaign module) or razvan?
