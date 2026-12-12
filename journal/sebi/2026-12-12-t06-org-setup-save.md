# 2026-12-12 — T06 organization setup: save + step indicator

- Contributor: sebi
- Task: T06 (M11.1/M11.2), step 1 of the onboarding form

## What changed and why
- `hooks/use-organization-setup.ts`: new `useSaveOrganization()` wrapping the generated `organizationsCreateOrganizationMutation` (`POST /api/v1/organizations/`). Exposes `saveOrganization(payload)` (rejects with `ApiError`), `organization`, `error`, `isSaving`, `isSaved`, `reset`. `useOrganizationSetup` (list/search for the pickers) is unchanged.
- `app/setup/organization/page.tsx`: form now calls `saveOrganization`. Client-side checks for name, website and the three pickers; API errors are shown in an alert; after success the form shows "Saved" and the button is disabled (prevents creating duplicates).
- `app/setup/organization/layout.tsx`: progress indicator (Organization / ICP / Product, current step highlighted) and a "Step 1 of 3" label above the heading.

## Files touched
- frontend/src/hooks/use-organization-setup.ts
- frontend/src/app/setup/organization/page.tsx
- frontend/src/app/setup/organization/layout.tsx

## Architectural decisions
- The API contract (Razvan's `OrganizationCreate`) takes ONE `industry_code`, `home_country_code` and `primary_language_code`, while the pickers are multi-selects. The page keeps only the last pick per field (a new pick replaces the old one) and labels are now singular. If several industries/countries/languages are wanted, the backend schema needs to change first — to be raised to Razvan.
- The step labels "ICP" and "Product" are taken from the T06 description ("profile/ICP/product forms"); the final list of onboarding steps is not defined anywhere yet. Constants `SETUP_STEPS` / `CURRENT_STEP` in the layout.

## Checks
- `tsc --noEmit` and `eslint` on touched files: clean (run inside the frontend container).
- Manual in the browser (logged in as the local seed admin): empty submit shows the validation alert; filling name, website, industry, country, language and saving shows "Saved".
- DB (`docker compose exec db psql -d app`): one row in `organization` with the submitted name/website, `industry_code=0112`, `home_country_code=AL`, `primary_language_code=aari1239`, `onboarding_state=draft`, `deletion_state=active`, owned by the logged-in user.
- Needed `alembic upgrade head` in the backend container first (organization/ICP migrations from razvan were not applied locally).

## Limitations / follow-ups
- No redirect after saving: steps 2 and 3 do not exist yet.
- The form always creates; it does not load or update an existing organization (user opening the page twice can create a second one — the API has no one-per-user rule that was checked).
- Website must include the scheme (`https://`), enforced by the browser `type="url"` check; the API normalizes with a trailing slash.
- A test row ("Acme Test Inc.") was left in the local dev DB.
