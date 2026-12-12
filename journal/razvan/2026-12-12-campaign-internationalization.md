# Campaign internationalization persistence

- Contributor: razvan
- Task: User-requested campaign internationalization and a slim generation/render pipeline; no technical task ID assigned.

## What changed
- Added `CampaignStatus` with `working` and persisted source-campaign linkage on campaign rows.
- Added `campaign_target_country` join model and migration for selected country codes.
- Added authenticated `POST /campaign-internationalizations/`. It validates source campaign organization ownership and country references, then creates a child campaign row with `working` status and selected countries. This creation endpoint does not itself queue generation; the explicit `/start` endpoint does.
- Campaign list/get responses now include source campaign ID, status, and target country codes. Campaign listings batch-load target countries.
- Added per-country generation records and a second migration for status, localized headline/body/CTA/rationale, inferred target language, errors, and output video asset ID.
- Added authenticated `POST /campaign-internationalizations/{campaign_id}/start` and `GET /campaign-internationalizations/{campaign_id}/results`. Starting queues one Taskiq job per target country after the pending result rows commit.
- Each job loads source campaign text, product facts, country, and one ready source video; calls the configured chat provider for structured localized copy; commits that copy before TTS/rendering; synthesizes narration via ElevenLabs; and replaces the source video's audio with the localized narration using FFmpeg. The rendered MP4 is uploaded to private object storage and saved as a ready video asset linked from the country result.
- Registered the task in worker/scheduler Compose commands and installed FFmpeg in the backend image. Campaign internationalization copies the source campaign's product links.

## Files touched
- `backend/app/modules/campaign/enums.py`
- `backend/app/modules/campaign/models.py`
- `backend/app/modules/campaign/schemas.py`
- `backend/app/modules/campaign/service.py`
- `backend/app/modules/campaign_internationalization/` (new module)
- `backend/app/infrastructure/tasks/campaign_internationalization.py`
- `backend/app/alembic/env.py`
- `backend/app/alembic/versions/f2a7c9d4e610_add_campaign_internationalization.py`
- `backend/app/alembic/versions/71bc8a4d5e20_add_campaign_country_generations.py`
- `backend/app/api/router.py`, `compose.yaml`, `backend/Dockerfile`

## Architectural decisions
- Stored each internationalization request as a new `campaign` row referencing its source campaign; a normalized join table stores its target countries. This keeps campaign status on the campaign record and supports multiple country selections without a JSON column.
- The new child campaign copies the source campaign name and has no input version until later workflow logic creates one.
- The slim first run skips the full T03 run/stage/outbox lifecycle. It creates durable per-country result rows and relies on Taskiq retries; this is not a substitute for the full documented workflow.
- The video output replaces source audio with localized narration. It does not add localized on-screen captions, cuts, QA, research evidence, strategy approvals, or final human review.

## Checks
- Ruff check and format check passed for campaign modules, the new module, API router, and Alembic environment.
- Python compile check and `git diff --check` passed.
- `docker compose config --quiet` passed; a static migration graph check found the single head `71bc8a4d5e20`.
- `docker compose ps` and live end-to-end execution could not run because Docker socket access was denied. Alembic head/SQL validation remains unavailable: configured virtualenv points to missing `/usr/local/bin/python3` and its wrapper shebang points to missing `/app/.venv/bin/python`; system Python does not have SQLAlchemy/Alembic installed. Startup `git fetch origin` also could not update `.git/FETCH_HEAD` because Git metadata is read-only.

## Limitations and follow-up
- No UI was added; the API supports creation, start, polling, and retrieving the generated video through the existing asset URL endpoint.
- Internationalized campaigns have no independent input version; generation reads the source campaign's latest input and products. One ready video asset is required.
- The language is inferred by the model from the target country because the create flow accepts countries but no target language. Review is needed for multilingual countries.
- Existing uncommitted schedule and campaign-product migrations were retained; migration order is `d4e8f2a6c910` → `f2a7c9d4e610` → `9c1f4a7b2d35` → `71bc8a4d5e20`.
