# 2026-12-12 — Campaign and CampaignInputVersion Model Module & Migration

- **Contributor**: `alex`
- **Task**: User-requested schema slice for section 5 (`campaign` + `campaign_input_version`) keeping only `name`, `product_version_id` (mapped to `product_id`), `original_text`, `asset_ids[]` (mapped to `campaign_input_asset`), `source_country`, `source_language`, and `objective`.

## What changed and why
- Created `backend/app/modules/campaign/` (`__init__.py`, `enums.py`, `models.py`):
  - `CampaignObjective(StrEnum)`: `ticket_sales`, `awareness`, `presale`.
  - `Campaign`: organization-scoped campaign record (`id`, `organization_id` -> `organization.id`, `name`, `created_at`, `updated_at`).
  - `CampaignInputVersion`: versioned campaign input (`id`, `campaign_id` -> `campaign.id` `ON DELETE CASCADE`, `version` with `>= 1` and unique `(campaign_id, version)`, `product_id` -> `product.id`, `original_text`, `source_country_code` -> `country.alpha2_code`, `source_language_code` -> `language.glottocode`, `objective` using non-native `Enum(CampaignObjective)`, `created_at`).
  - `CampaignInputAsset`: relational link table (`campaign_input_version_id` -> `campaign_input_version.id` `ON DELETE CASCADE`, `asset_id` -> `asset.id` `ON DELETE CASCADE`) representing `asset_ids[]` with foreign-key integrity.
- Registered `CampaignObjective`, `Campaign`, `CampaignInputVersion`, and `CampaignInputAsset` in `backend/app/alembic/env.py`.
- Added Alembic migration `backend/app/alembic/versions/a8f4c2d9e1b0_add_campaign_and_input_version.py` (`down_revision = "1ed0daa19ca4"`).

## Files touched
- `backend/app/modules/campaign/__init__.py` (new)
- `backend/app/modules/campaign/enums.py` (new)
- `backend/app/modules/campaign/models.py` (new)
- `backend/app/alembic/env.py`
- `backend/app/alembic/versions/a8f4c2d9e1b0_add_campaign_and_input_version.py` (new)

## Architectural decisions raised to Razvan
- **`product_id` instead of `product_version_id`**: The codebase currently defines `product` (not `product_version`), so `campaign_input_version.product_id` references `product.id`.
- **`campaign_input_asset` link table for `asset_ids[]`**: Modeled as a composite-PK join table (`campaign_input_version_id`, `asset_id`) with `ON DELETE CASCADE` rather than a JSON array, matching `organization_language`, `organization_profile_market`, `icp_language`, and `icp_occupation`.
- **`source_country_code` / `source_language_code` FKs**: Aligned with `Organization.home_country_code` (`country.alpha2_code`, `max_length=2`) and `Organization.primary_language_code` (`language.glottocode`, `max_length=8`).
- **`CampaignObjective` enum values**: Initialized with `ticket_sales`, `awareness`, `presale` from the onboarding schema spec.

## Checks run
- `cd backend && uv run alembic heads` — **passed** (`a8f4c2d9e1b0 (head)`).
- `cd backend && uv run alembic upgrade 1ed0daa19ca4:a8f4c2d9e1b0 --sql` — **passed** (valid PostgreSQL DDL generated offline).
- `cd backend && uv run ruff check app/modules/campaign app/alembic/env.py` — **passed**.
- `cd backend && uv run ruff format --check app/modules/campaign app/alembic/env.py` — **passed**.
- `cd backend && uv run mypy app/modules/campaign` — **passed** (0 issues across 3 files).
- `cd backend && uv run ty check app/modules/campaign` — **passed**.
- `git diff --check` — **passed**.

## Limitations & follow-up
- Startup `git fetch origin` could not write `.git/FETCH_HEAD` inside the sandbox.

## Migration execution & Campaign CRUD layers (T11 slice)
- Ran `docker compose run --rm backend bash scripts/prestart.sh` against PostgreSQL: `alembic upgrade head` applied `a8f4c2d9e1b0` and `app/initial_data.py` completed.
- Added `backend/app/modules/campaign/schemas.py`, `repository.py`, `service.py`, and `router.py`, and registered `campaign_router` in `backend/app/api/router.py`:
  - `GET /api/v1/campaigns/` — lists all campaigns for `CurrentOrganization` with batch-loaded latest `CampaignInputVersion` and `asset_ids` (avoids N+1 queries).
  - `POST /api/v1/campaigns/` — creates `Campaign`, initial `CampaignInputVersion` (`version=1`), and `CampaignInputAsset` rows after verifying organization ownership of `product_id`/`asset_ids` and existence of `source_country_code`/`source_language_code`.
  - `GET /api/v1/campaigns/{campaign_id}` — returns a single campaign with its latest input version.
  - `PATCH /api/v1/campaigns/{campaign_id}` — updates `name` and, when any input field changes, appends a new immutable `CampaignInputVersion` (`version + 1`) with updated `CampaignInputAsset` links.
  - `DELETE /api/v1/campaigns/{campaign_id}` — deletes an organization-owned campaign (cascading to input versions and asset links).
- **Checks run**:
  - `docker compose run --rm backend bash scripts/prestart.sh` — **passed**.
  - `uv run ruff check app/modules/campaign app/api/router.py` & `uv run ruff format --check app/modules/campaign app/api/router.py` — **passed**.
  - `uv run mypy app/modules/campaign app/api/router.py` — **passed** (0 issues across 8 files).
  - `uv run ty check app/modules/campaign app/api/router.py` — **passed**.
  - Verified `app.openapi()` includes `/api/v1/campaigns/` and `/api/v1/campaigns/{campaign_id}`.
