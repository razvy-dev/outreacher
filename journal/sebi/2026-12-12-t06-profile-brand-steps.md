# 2026-12-12 — T06 onboarding: Profile and Brand steps (Product removed)

- Contributor: sebi
- Task: T06 (M11.1/M11.2), onboarding form steps. Product is out of the schema, so the flow is now Organization -> Profile -> Brand -> ICP.

## What changed and why
- New step 2 `/setup/profile/[organizationId]`: `ProfileForm` saves with `POST /organizations/{id}/profile` (`useSaveOrganizationProfile`). Fields: `description` (required, max 300 per the product spec; the API allows 10000), `positioning` (required, max 5000), `market_ids` (optional multi-select, max 100).
- New step 3 `/setup/brand/[organizationId]`: `BrandForm` saves with the multipart `POST /brands/` (`useSaveBrand`: JSON in the `brand` form field, files as `logo_files`, `font_files`, `brand_guide_file`). Fields: voice (description and/or keywords, one is required) as `voice: {description?, tags?}`, `slang_level` (none/moderate/high, "Not sure" sends null), `colors` as `[{hex, role}]`, `fonts` as `[{name, license_ok}]`, `visual_style`, plus logo, font and brand-guide uploads (100 MB each, client-checked).
- Flow: organization redirects to profile, profile to brand, brand to ICP (now "Step 4 of 4"; the ICP success notice no longer mentions a product step). `SETUP_STEPS` is `Organization, Profile, Brand, ICP`.
- Resume: neither module has a GET endpoint, so a 409 on save (`organization_profile_conflict` / `brand_already_exists`) shows an "already defined" notice with a link to the next step.
- Markets picker: `useOrganizationSetup` got a `markets` resource (`GET /markets/` and `/markets/search`) and `MarketMultiSelect` wraps `SetupMultiSelect`.
- Shared UI extracted to `components/setup/setup-ui.tsx` (`Notice`, `LinkButton`, `Section`, `FieldError`); the ICP page and form now import it instead of keeping local copies.

## Files touched
- frontend/src/hooks/use-profile-setup.ts (new), use-brand-setup.ts (new), use-organization-setup.ts
- frontend/src/components/setup/profile-form.tsx (new), brand-form.tsx (new), setup-ui.tsx (new), setup-shell.tsx, icp-form.tsx
- frontend/src/components/inputs/market-multi-select.tsx (new)
- frontend/src/app/setup/profile/[organizationId]/{layout,page}.tsx (new)
- frontend/src/app/setup/brand/[organizationId]/{layout,page}.tsx (new)
- frontend/src/app/setup/icp/[organizationId]/{layout,page}.tsx (step number and copy), frontend/src/app/setup/organization/page.tsx (redirect)

## Architectural decisions to raise with Razvan
- FIXED (backend change in Razvan's brand module, approved by the user, please review): `POST /brands/` returned 500 whenever a logo was uploaded, because `BrandService.create` put `uuid.UUID` values into `Brand.logo_asset_ids` (JSON column; `TypeError: Object of type UUID is not JSON serializable`). Now `Brand.logo_asset_ids` is typed `list[str]` (models.py), the service stores `str(asset.id)` and converts back with `uuid.UUID(...)` for `BrandPublic`. No migration needed (the column is already JSON; the stored shape is unchanged for readers). Files: `backend/app/modules/brand/models.py`, `service.py`. Checks: ruff check, ruff format check on service.py and mypy on `app/modules/brand` pass; browser save with 1 and 2 logos returns 201 and the ids are stored. Not fixed (pre-existing): `repository.py` import order and `models.py` formatting flagged by ruff.
- `voice`, `colors` and `fonts` are free dicts in the API. Keys chosen by the frontend: `voice.description` / `voice.tags`, colors `hex` / `role` (primary, secondary, accent, background, text), fonts `name` / `license_ok`. The spec names these `rol`, `nume`, `asset_id`; confirm the contract.
- Font files are uploaded separately from the `fonts` entries and nothing links a font entry to its asset (the spec has `asset_id` per font).
- Profile: the spec has `current_markets` / `target_markets` with country, language and motive, but the API only takes a flat `market_ids` list of IAB taxonomy nodes. `brand_story` and `founder_persona` (P1) have no API field, so they are not in the form.
- Description max 300 is stricter than the API (10000); chosen to follow the product spec.

## Checks
- `tsc --noEmit` and `eslint src` clean (frontend container).
- Browser, logged in as the local seed admin, on "Visual Check Org": profile validation (both required fields, focus on the first invalid), picker listing and selecting markets, save then redirect to brand; DB has the profile row and both market links. Brand validation (voice required, bad hex, empty font name), save with voice, slang, colour, font and guide PDF: redirected to ICP and DB row correct (`slang_level=moderate`, `colors`, `fonts`, guide asset set). Saving again on profile showed "Profile already defined".
- Brand with logos saved after the backend fix above (201, ids stored). Brand 409 notice not exercised in the browser (same pattern as profile, keyed on `payload.code`).
- The market picker was tested with two temporary rows inserted into `market` (the seeder was not run); they were deleted afterwards.

## Limitations / follow-ups
- Neither step can edit existing data (no GET/PATCH for profile or brand in the API).
- Test data left in the local dev DB: the profile, the brand and the assets of "Visual Check Org". The failed saves before the backend fix left orphan assets (2 logos, 1 font, 1 guide) with no brand row. Brands were also saved for "Sebi si barbie" and "test2".
- The markets table is empty until `seed_markets.py` runs, so the picker shows "No markets found" locally.

## Follow-up: prefix matches first in country/language search
- `search_countries` / `search_languages` (backend `country/repository.py`, `language/repository.py`, Razvan's modules, change requested by the user) still match by substring but now order names that start with the query first, then alphabetically. Typing "ro" lists Romania before Cameroon; "rom" lists Roma, Romagnol, Romam, Romanian… before names that only contain it. Applied in SQL so pagination stays correct; no schema or API contract change.
- Checks: ruff, ruff format and mypy pass on the two repositories; verified through `GET /countries/search` and `/languages/search`.
