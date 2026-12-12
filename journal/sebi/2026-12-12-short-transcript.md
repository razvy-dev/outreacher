# Short transcript (speech-to-text after upload)

- Contributor: sebi (assumed from the Shorts CRUD ownership; no name was assigned in the request)
- Task: after a short is uploaded, transcribe its audio with the existing `audio_to_text` package and store it in a new `short.transcript` column.

## What changed and why

- `short.transcript` (`TEXT`, nullable) added to the `Short` model, migration `c7a3e9d1b6f4` (down_revision `b5e7c1a9d3f2`, the head).
- `ShortPublic` now returns `transcript` (null until transcription finishes). `ShortUpdate` is unchanged, so the transcript is not user-editable.
- New Taskiq task `shorts.transcribe` in `app/infrastructure/tasks/shorts.py`. `ShortService.create` enqueues it after the short row is committed. The task:
  - skips if `ELEVENLABS_API_KEY` is unset, the short was deleted, or the asset upload FAILED;
  - raises `AssetNotReadyError` while the asset is not READY, so the broker retries (`max_retries=8`, `delay=5`, exponential) until the worker has uploaded the file to the bucket;
  - downloads the object with `download_bytes`, calls `audio_to_text.build_client("elevenlabs", ...)` with `ELEVENLABS_STT_MODEL`, and `max_bytes=ASSET_MAX_UPLOAD_BYTES` (the default 25 MiB cap is too small for videos);
  - writes `result.text` to `short.transcript`. An STT error is logged and leaves the transcript NULL.
- A failed enqueue does not fail the upload (logged, transcript stays NULL).
- `compose.yaml`: `app.infrastructure.tasks.shorts` added to the `worker` and `scheduler` commands.
- Frontend generated client regenerated (`types.gen.ts`, `zod.gen.ts`: `transcript?: string | null`).

## Files touched

- `backend/app/modules/short/{models,schemas,service}.py`
- `backend/app/alembic/versions/c7a3e9d1b6f4_add_short_transcript.py` (new)
- `backend/app/infrastructure/tasks/shorts.py` (new)
- `compose.yaml`
- `frontend/src/lib/api/generated/{types.gen,zod.gen}.ts`

## Architectural decisions raised to Razvan

- New column on `short` and new field on the `ShortPublic` contract. Status: pending review.
- Transcription runs as an async Taskiq job, not in the request, so it does not block the upload. Status: pending review.
- The video file itself is sent to the STT provider (ElevenLabs Scribe accepts video containers); no ffmpeg audio extraction step. Status: pending review.

## Checks

- `ruff check`, `ruff format --check`, `mypy`, `ty` on the changed files: pass. Whole-repo `ruff check app` still reports 8 pre-existing errors in unrelated files.
- `alembic upgrade head` applied on the local compose DB; single head `c7a3e9d1b6f4`.
- Worker recreated with the new task module and starts without import errors.
- Task logic exercised with mocked session, storage and STT client: not-ready raises for retry, FAILED asset is skipped, a READY asset stores the transcript.

## Limitations / follow-ups

- No live run: no campaigns exist in the local DB and a real ElevenLabs call was not made, so the full upload-to-transcript path and `scribe_v2` on a real video are unverified.
- Files over `ASSET_MAX_UPLOAD_BYTES` can't exist; providers may still reject large files, in which case the transcript stays NULL (only logged).
- Retries cover about 5 min of waiting for the bucket upload; a slower upload leaves the transcript NULL, with no re-trigger endpoint.
- The transcript is plain text only (no word/sentence timecodes stored).
