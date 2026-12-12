# 2026-12-12 — Railway Meilisearch check, scheduler env fix, and asset upload fix

- **Contributor**: `alex`
- **Task ID**: Infrastructure / runtime debugging on Railway (`meilisearch`, `scheduler`, `knowledge/chat` `409 knowledge_guide_not_ready`)

## Findings on Railway (`OutReacher` / `production`)

1. **Meilisearch (previously reported 503)**:
   - The `meilisearch` service (`getmeili/meilisearch:v1.59.0`) is deployed and Online at `http://meilisearch.railway.internal:7700`.
   - `MEILISEARCH_URL` is configured identically on both `backend` and `worker`.
   - `MEILISEARCH_API_KEY` on both `backend` and `worker` matches `MEILI_MASTER_KEY` on `meilisearch` (SHA-256 prefix verified without exposing secrets).
   - Live `backend` and `meilisearch` logs show `POST /api/v1/search/reindex` returning `200 OK` and indexing 8 products and 5 campaigns.
   - Note: `meilisearch` has no persistent volume attached, so its indexes are ephemeral across redeploys and must be reindexed afterward.

2. **Knowledge / Chat (`409 knowledge_guide_not_ready`) — root cause**:
   - `backend/app/modules/organization_knowledge/service.py` requires every attached guideline asset to have `processing_status == READY` before refreshing the knowledge index.
   - Previously, `AssetService.create_upload()` wrote uploaded files to a container-local path (`ASSET_STAGING_DIR = /var/lib/outreacher/asset-staging`) and enqueued `assets.upload_to_s3` on Redis for `worker` to upload to S3.
   - On Railway, `backend` and `worker` are separate services with no shared volume (`railway volume list` shows only `postgres-volume` and `redis-volume`).
   - Worker deployment `37f2aeb7-c05d-443e-84b1-5f2a3e6435e9` logs confirmed repeated `FileNotFoundError: [Errno 2] No such file or directory: '/var/lib/outreacher/asset-staging/<uuid>.upload'`, exhausting retries and leaving assets `FAILED` (also causing `AssetNotReadyError` in `transcribe_short`).

3. **`scheduler` service on Railway**:
   - Was crashing on boot with Pydantic `ValidationError` for `DATABASE_URL` because the value had a stray leading double quote (`"postgresql://...`).
   - Stripped the stray quote via `railway variable set --service scheduler`; new deployment `d2331676-7d08-41b9-b161-74dcfb44c322` booted cleanly.
   - Follow-up: `scheduler` logs show `Uvicorn running on http://0.0.0.0:8000` instead of `taskiq scheduler app.infrastructure.tasks.broker:scheduler ...`, and it still has placeholder `OPENAI_API_KEY` (`place-your-key-here`), no `MEILISEARCH_*`, and no S3 env vars.

## What changed and why

- **Railway env fix**: Removed the stray leading double quote from `DATABASE_URL` on the `scheduler` service.
- **Direct S3 upload in `AssetService.create_upload()`** (`backend/app/modules/assets/service.py`):
  - Streams the uploaded file to the local temp file (for sha256 checksum & size limit enforcement), saves the `Asset` row, transitions to `PROCESSING`, uploads directly via `get_storage_service().upload(...)`, marks `READY` (or `FAILED` and raises `StorageError` / `AppError(503, "asset_upload_failed")`), and always removes the temp file in `finally`.
  - Removes the dependency on a shared `ASSET_STAGING_DIR` filesystem between `backend` and `worker`.
  - Kept `backend/app/infrastructure/tasks/assets.py` untouched so the existing registered Taskiq task remains intact.

## Files touched

- `backend/app/modules/assets/service.py`
- `journal/alex/2026-12-12-railway-meilisearch-and-asset-upload-fix.md`

## Architectural decisions raised to Razvan

- **Asset upload storage flow (`T04`)**: Moving S3 upload from the `assets.upload_to_s3` Taskiq job (which assumed a shared local staging volume) directly into `AssetService.create_upload()` fixes multi-container deployments like Railway where `backend` and `worker` cannot share a volume. Status: implemented locally for Alex's Railway unblock; needs review by Razvan/Sebi before deciding whether to retire `assets.upload_to_s3` and `ASSET_STAGING_DIR`.
- **Railway `scheduler` start command & env parity**: `scheduler` is currently running Uvicorn instead of `taskiq scheduler` and lacks `MEILISEARCH_*`, S3, and real `OPENAI_API_KEY` variables. Status: flagged, not changed.
- **Meilisearch persistence**: Adding a Railway volume for `meilisearch` would avoid losing indexes on redeploy. Status: flagged, not changed.

## Checks run and results

- `railway status`, `railway volume list`, `railway logs`, and hashed/non-secret `railway variables` inspection across `meilisearch`, `backend`, `worker`, `scheduler`.
- `curl https://outreacher-api.up.railway.app/api/v1/utils/health-check/` -> `200`.
- `railway deployment list --service scheduler` + logs after `DATABASE_URL` fix -> `SUCCESS` (`d2331676-7d08-41b9-b161-74dcfb44c322`).
- `backend/.venv/bin/mypy backend/app/modules/assets/service.py` -> `Success: no issues found in 1 source file`.
- `backend/.venv/bin/ruff check backend/app/modules/assets/service.py && backend/.venv/bin/ruff format backend/app/modules/assets/service.py --check` -> `All checks passed! 1 file already formatted`.
- `cd backend && .venv/bin/ty check app/modules/assets/service.py` -> `All checks passed!`.

## Known limitations, follow-up work, and handoffs

- The fix in `backend/app/modules/assets/service.py` is local only (Git kept read-only per repo rules). Commit, push, and deploy `backend` to Railway for it to take effect in production.
- Previously uploaded brand guideline assets in Postgres (such as for `demo.nibiru@example.com`) are already marked `FAILED` and their temp files are gone; after deploying, re-upload the brand guideline and call `POST /api/v1/organizations/{id}/knowledge/refresh`.
- Also check `scheduler` start command on Railway so it runs `taskiq scheduler` instead of Uvicorn.
