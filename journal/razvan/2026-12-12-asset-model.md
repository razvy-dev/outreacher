# Asset persistence model

- **Contributor**: `razvan`
- **Task**: Shared T04 persistence foundation — add asset model and migration.
- Added `AssetKind` and `AssetProcessingStatus` enums and an organization-scoped `Asset` SQLModel with opaque storage key, checksum, MIME type, size, optional duration/dimensions, kind, origin and processing status.
- Added Alembic migration `d7a2c9e4f610` after the ICP migration and registered the asset metadata with Alembic.
- **Files touched**: `backend/app/modules/assets/__init__.py`, `backend/app/modules/assets/enums.py`, `backend/app/modules/assets/models.py`, `backend/app/alembic/env.py`, `backend/app/alembic/versions/d7a2c9e4f610_add_asset_table.py`.
- **Architectural decisions**: `asset` references `organization.id`; storage keys are unique and stored as opaque keys, not public paths. Duration is an integer in milliseconds per the technical spec. Rights are intentionally separate and not included in this foundational asset table; the PDF specifies a separate `asset_rights` record for T04 integration.
- **Checks**: Python AST parsing passed for all five changed Python files; `git diff --check` passed. Migration was not applied to a database. Backend lint and runtime checks were not run.
- **Limitations and handoff**: Sebi still owns T04 upload/probe/download, authenticated access, media limits, rights records and resource enforcement. The required startup `git fetch origin` failed because `.git/FETCH_HEAD` is read-only.

## Asset database save service

- Added `AssetRepository.save()` to persist and refresh an asset, and `AssetService.save()` to enforce current-user organization ownership and active organization state before saving.
- Duplicate storage keys and other integrity conflicts roll back the transaction and return a structured 409 `AppError`.
- **Files added**: `backend/app/modules/assets/repository.py`, `backend/app/modules/assets/service.py`.
- **Checks**: Python syntax parsing and `git diff --check` passed. No database/API flow was run; this is DB persistence only and does not upload content to S3.

## Queued S3 upload and signed asset URLs

- Added authenticated multipart `POST /assets/`. `AssetService.create_upload()` receives the `UploadFile`, validates organization ownership/status, streams file data in 1 MiB chunks to a private staging file, computes SHA-256 and size during the copy, saves a pending asset row, then queues an `assets.upload_to_s3` Taskiq job.
- The worker opens the staged file as a stream, uploads it through `IStorageService`, and updates the row to `processing`, `ready`, or `failed`. The API exposes `GET /assets/{asset_id}` for upload status and `GET /assets/{asset_id}/url` for a short-lived URL signed from the row's opaque `storage_key`; URL generation does not download the object into backend memory.
- Added `ASSET_STAGING_DIR` and `ASSET_MAX_UPLOAD_BYTES` settings (100 MiB default), and a named volume mounted into both API and worker containers. Registered the task module with worker and scheduler commands. Regenerated the frontend API client.
- **Architectural decision**: Taskiq's JSON queue cannot carry a request-scoped `UploadFile`, and queueing the whole file payload would copy up to 100 MiB into Redis and worker memory. The service therefore writes the upload in chunks to a private shared staging volume and queues only the asset ID and staged filename. Local Compose mounts one named volume into API and worker. Deployment services must mount a shared persistent volume at `ASSET_STAGING_DIR`. Database commit precedes queue enqueue per current Taskiq conventions; no transactional outbox exists in this path, so a process crash between those steps can leave a pending row and staged file.
- **Files added/updated**: asset router/schemas/service/repository, `backend/app/infrastructure/tasks/assets.py`, settings, API router, Compose worker/scheduler task registration and shared volume, generated frontend API client, and this journal.
- **Checks**: focused Ruff lint and format, mypy, and ty checks passed; frontend ESLint passed; generated client completed from the local OpenAPI schema. `git diff --check` passed. A live upload, S3 operation, worker integration, and DB migration were not run.
- **Limitations**: storage credentials and a configured S3 bucket are required for jobs to reach `ready`; presigned URLs are available only for ready assets and expire after the configured TTL. Queue errors mark the persisted row failed. Sebi still owns rights records, media probing/validation and full T04 resource enforcement.
