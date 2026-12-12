# 2026-12-12 — Shorts CRUD (backend)

- Contributor: sebi (inferred from branch `sebi-new` / `journal/sebi/`; no task ID, requested directly).
- Task: CRUD for "shorts" (short videos). Every file goes to the bucket and has its own `asset` row. A short stores: date, campaign id, asset id, name.
- Only `video/*` uploads are accepted (a client sending `application/octet-stream` gets a 422).

## What changed
- New module `app/modules/short/` (`models`, `schemas`, `repository`, `service`, `router`), table `short`:
  `id`, `campaign_id` (FK campaign, ON DELETE CASCADE, indexed), `asset_id` (FK asset, ON DELETE CASCADE, unique), `name` (255), `date`.
  `date` defaults to now (UTC) and can be sent on create/update. Naive datetimes are treated as UTC.
- Endpoints (`/api/v1/shorts`, tag `shorts`, scoped to the current organization through the campaign):
  - `POST /` multipart: `file`, `campaign_id`, `name`, optional `date`. Only `video/*` accepted. Reuses `AssetService.create_upload` (kind `video`, origin `short_upload`), so the file is staged, an `asset` row is saved and the Taskiq worker uploads it to the bucket.
  - `GET /?campaign_id=` -> `{data, count}`; `GET /{id}`. Responses include `mime`, `size` and the asset `processing_status` (`pending` -> `ready`).
  - `GET /{id}/url` presigned URL through `AssetService.get_url` (409 until the upload is `ready`).
  - `PATCH /{id}` JSON `name` and/or `date` (no file replacement).
  - `DELETE /{id}` deletes the asset row (DB cascade removes the short), then deletes the bucket object, best-effort and logged.
- Migration `b5e7c1a9d3f2_add_short_table.py` (hand-written, `down_revision = 81eaf5fd8c15`, the merge head).
- `app/alembic/env.py`: imports `Short` and the campaign models. Campaign models were not imported there, so autogenerate would have tried to drop the campaign tables.
- `app/api/router.py`: router registered.

## Files touched
- backend/app/modules/short/{__init__,models,schemas,repository,service,router}.py (new)
- backend/app/alembic/versions/b5e7c1a9d3f2_add_short_table.py (new)
- backend/app/alembic/env.py, backend/app/api/router.py

## Architectural decisions (to raise to Razvan)
- New table `short` and new module. Flagged, not yet confirmed.
- No new `AssetKind`: shorts reuse `video`, so `app/modules/assets` and its enum are untouched.
- Deleting a short deletes its asset and bucket object (the asset belongs to the short).
- `short` has no `organization_id`; ownership is checked via `campaign.organization_id`.
- `date` column is `timestamp without time zone` like the other tables (SQLModel still binds tz-aware values).

## Checks
- Applied the migration in the local Docker stack (`alembic upgrade head`, head is `b5e7c1a9d3f2`) and checked `\d short`.
- `ruff check` and `ruff format --check` clean on the new files. `mypy app` reports 24 errors in 5 files, none in the new code. `ty check` reports errors only in `alembic/seeders`. These come from `ai/messages` and the seeders (so `scripts/lint.sh` still fails as a whole).
- Manual end-to-end run (FastAPI `TestClient` against the real DB, auth dependencies overridden, temp campaign, tiny fake mp4): non-video -> 422, unknown campaign -> 404, create -> 201, list/get, worker uploaded to the bucket (`ready`), presigned URL 200, empty patch -> 422, patch name/date, delete, then 404 and an empty list. Test campaign, asset row and bucket object removed afterwards. Not run through the real login cookie or the frontend.

## Limitations / follow-ups
- `create_upload` commits on its own. If the `short` insert fails afterwards (only a rare constraint error once validation passes), an orphan asset stays behind.
- Deleting a campaign cascades to `short` rows but leaves their `asset` rows and bucket objects behind. Deleting a short while its upload is still queued can leave a bucket object (the worker skips a missing asset but the staged file is removed, so this is unlikely).
- Frontend hey-api client regenerated (`OPENAPI_INPUT=http://backend:8000/api/v1/openapi.json npm run api:generate` inside the frontend container, since the host has no node). Only the six `shorts*` operations were added (SDK, types, zod, react-query); `tsc --noEmit` is clean. No UI uses them yet.
