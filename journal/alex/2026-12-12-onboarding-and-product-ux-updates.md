# 2026-12-12 — Product venue address, Country→Language auto-selection, Brand file picker UX, and ICP gender split auto-balance

- **Contributor**: `alex`
- **Task**: User-requested UX and schema updates across `/dashboard/product/add` and onboarding steps 1, 3, and 4 on branch `alex-dev2`.

## What changed and why

1. **Product `venue_address` replacing `venue_latitude` / `venue_longitude`**
   - Replaced `venue_latitude` and `venue_longitude` (and their range check constraints) on `Product` (`backend/app/modules/product/models.py`, `schemas.py`, `service.py`) with nullable `venue_address: str | None`.
   - Added Alembic migration `1ed0daa19ca4` (`backend/app/alembic/versions/1ed0daa19ca4_replace_product_venue_coords_with_.py`).
   - Updated `frontend/src/components/products/product-form.tsx` to render a `Venue address` string input instead of latitude/longitude inputs.

2. **Organization setup — Country auto-selects primary language + additional languages**
   - Added `OrganizationLanguage` (`organization_language` join table) in `backend/app/modules/organization/models.py`, registered in `backend/app/alembic/env.py`, and created via migration `1ed0daa19ca4`.
   - Extended `OrganizationCreate`, `OrganizationUpdate`, and `OrganizationPublic` with `additional_language_codes: list[str]`, normalized in `OrganizationService` to deduplicate and exclude `primary_language_code`.
   - Added `COUNTRY_PRIMARY_ISO639_3` in `backend/app/modules/country/default_language.py`, `LanguageRepository.get_by_iso639_3` / `get_first_for_country`, `CountryService.get_default_language`, and `GET /api/v1/countries/{alpha2_code}/default-language`.
   - Regenerated `frontend/src/lib/api/generated/` via `npm run api:generate`.
   - Added `useCountryDefaultLanguage` in `frontend/src/hooks/use-organization-setup.ts` and updated `frontend/src/app/setup/organization/page.tsx` so selecting a country auto-selects its primary language while keeping `LanguageMultiSelect` multi-select for adding additional languages (sent as `primary_language_code` + `additional_language_codes`).

3. **Brand setup — Custom file picker trigger (no native "No file chosen" / "no files selected")**
   - Updated `frontend/src/components/setup/brand-form.tsx` (`FilePickerButton`) to hide the native `<input type="file">` with `sr-only` and trigger it via a `Button` (`Choose files` / `Add more files`, `Choose file` / `Replace file`), while `FileList` continues displaying selected files with sizes and remove buttons.

4. **ICP setup — Gender split auto-balance (`Female` ↔ `Male`)**
   - Updated `frontend/src/components/setup/icp-form.tsx` (`handleGenderChange`) so entering a valid `Female` percentage automatically sets `Male` to `max(0, 100 - Female - Other)` (rounded to 2 decimals), and entering `Male` automatically updates `Female` symmetrically.

## Files touched

### Backend
- `backend/app/modules/product/models.py`
- `backend/app/modules/product/schemas.py`
- `backend/app/modules/product/service.py`
- `backend/app/modules/organization/models.py`
- `backend/app/modules/organization/schemas.py`
- `backend/app/modules/organization/repository.py`
- `backend/app/modules/organization/service.py`
- `backend/app/modules/organization/router.py`
- `backend/app/modules/country/default_language.py` (new)
- `backend/app/modules/country/service.py`
- `backend/app/modules/country/router.py`
- `backend/app/modules/language/repository.py`
- `backend/app/modules/language/service.py`
- `backend/app/alembic/env.py`
- `backend/app/alembic/versions/1ed0daa19ca4_replace_product_venue_coords_with_.py` (new)

### Frontend
- `frontend/src/lib/api/generated/*` (regenerated via `@hey-api/openapi-ts`)
- `frontend/src/components/products/product-form.tsx`
- `frontend/src/hooks/use-organization-setup.ts`
- `frontend/src/app/setup/organization/page.tsx`
- `frontend/src/components/setup/brand-form.tsx`
- `frontend/src/components/setup/icp-form.tsx`

## Architectural decisions raised to Razvan

- **Product location schema (`venue_address` vs `venue_latitude`/`venue_longitude`)**: Replaced `venue_latitude` and `venue_longitude` columns with `venue_address` in `Product` via migration `1ed0daa19ca4` (user-approved).
- **Organization multi-language persistence (`organization_language`)**: Kept `organization.primary_language_code` as the primary language FK and added `organization_language` for additional languages so existing callers of `primary_language_code` remain compatible while multi-language onboarding selections persist cleanly (user-approved).
- **Country primary language lookup**: Added `GET /api/v1/countries/{alpha2_code}/default-language` backed by a curated ISO 3166-1 → ISO 639-3 table with fallback to the first Glottolog language matching the country code, avoiding a schema change on `country`/`language` reference tables.

## Checks and Playwright flows run

- **Backend static checks** (`backend/`):
  - `mypy app/modules/product app/modules/organization app/modules/country app/modules/language` — **passed** (0 issues across 26 files).
  - `ty check` on the same modules — **passed**.
  - `ruff check` and `ruff format --check` on the same modules — **passed**.
  - Note: full `scripts/lint.sh` (`mypy app`) currently fails in pre-existing `app/infrastructure/ai/messages/{base,json_utils}.py`.
- **Frontend static checks** (`frontend/`):
  - `npx tsc --noEmit` — **passed**.
  - `npm run lint` (`eslint`) — **passed**.
- **Playwright end-to-end verification** (live Docker Compose stack at `http://localhost:3000`):
  - Signed in as `admin@example.com`.
  - `/setup/organization`: selected `Romania` → `Romanian` auto-selected; added `English`; saved organization and verified `primary_language_code = roma1327` and `additional_languages = {stan1293}` in PostgreSQL.
  - `/setup/brand/[organizationId]`: verified custom `Choose files` / `Choose file` buttons without native `"No file chosen"` text; uploaded test files (`logo.png`, `font.woff2`, `guide.pdf`) and verified button labels updated to `Add more files` / `Replace file` with files listed below.
  - `/setup/icp/[organizationId]`: entered `49` in Female → Male updated to `51`; entered `30` in Male → Female updated to `70`.
  - `/dashboard/product/add`: verified `Venue address` replaced latitude/longitude, submitted `"Summer Pass"` with `venue_address`, and verified persistence in PostgreSQL (cleaned up test records afterwards).

## Known limitations and handoffs

- **Razvan**: Review `1ed0daa19ca4` (`product.venue_address` and `organization_language`) and `COUNTRY_PRIMARY_ISO639_3` mapping.
- **Sebi**: Organization edit/settings screens (if added later) can read/update `additional_language_codes` from `OrganizationPublic` / `OrganizationUpdate`.
