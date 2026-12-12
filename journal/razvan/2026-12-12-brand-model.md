# Brand persistence model

- Contributor: razvan
- Task: Add a brand module, model, and migration for PDF section 2.5 (voice and visual).
- Added an organization-scoped `Brand` model with voice, slang level, color/font metadata, logo asset IDs, optional brand guide asset, and visual style. Added the `SlangLevel` enum, registered model metadata with Alembic, and added a migration after the asset table migration.
- Files touched: `backend/app/modules/brand/__init__.py`, `backend/app/modules/brand/enums.py`, `backend/app/modules/brand/models.py`, `backend/app/alembic/env.py`, `backend/app/alembic/versions/e83b2a1c7d40_add_brand_table.py`.
- Architectural decisions: one brand row per organization; voice is JSON to support text and tags; colors, fonts, and logo asset IDs are JSON lists following the PDF's structured entries/variants. The brand guide uses a direct asset foreign key. Logo list references are not individually FK-enforced in this model.
- Checks: Python AST parsing and `git diff --check` passed. Migration was not applied to a database; backend lint and runtime checks were not run.
- Limitations/follow-up: exact constraints for voice tags, colors, and font metadata can be validated in the T07 API schemas. The required startup `git fetch origin` could not update `.git/FETCH_HEAD` because Git metadata is read-only. Existing uncommitted asset work was preserved.

## Brand creation API

- Contributor: razvan
- Task: Add repository, service, and router for creating a brand profile with uploaded brand assets.
- Added multipart `POST /brands/` accepting JSON brand fields plus repeated logo/font uploads and an optional guide upload. The service authorizes the organization, queues each file through the existing asset staging/upload flow, then persists the brand row referencing generated asset IDs. Response includes the brand and pending/ready asset metadata.
- Files touched: `backend/app/modules/brand/schemas.py`, `backend/app/modules/brand/repository.py`, `backend/app/modules/brand/service.py`, `backend/app/modules/brand/router.py`, `backend/app/api/router.py`, and this journal.
- Architectural decisions: asset objects are queued before brand persistence; this follows the established post-commit asset pipeline and makes asset IDs immediately available to the brand record. Upload completion remains asynchronous. Each upload independently commits its asset row, so failures partway through multipart processing can leave unreferenced assets for later cleanup.
- Checks: Python AST parsing and `git diff --check` passed. Ruff/Mypy could not run: `uv` could not create a cache lock because the home cache is read-only, and system Ruff/Mypy are unavailable. No API/database flow was exercised.
- Limitations/handoff: this endpoint implements create only; no read/update routes or font license metadata validation yet. Uploads should ideally gain a batch/transactional lifecycle or cleanup task to address partial failures.
