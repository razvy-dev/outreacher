# 2026-12-12 — Settings: edit Organization, Profile, Brand and ICPs

- Contributor: sebi
- Task: no task ID; requested directly by sebi. Follow-up to T06: make every onboarding step editable from a Settings page, with several ICPs per organization.

## What changed and why

### Frontend
- New route `/dashboard/settings` (inside the dashboard shell). Tabs Organization / Profile / Brand / ICPs; state in the URL (`?tab=`, `?org=`, `?icp=<id>|new`), so links and the back button work. An organization picker appears when the user has more than one organization (default: newest). Arrow keys / Home / End move between tabs.
- Sidebar: Settings is now a link with an active state, and a Dashboard link was added. The account menu also links to Settings (the sidebar is hidden below `md`, so this is the mobile entry point).
- Every form has an edit mode: prefilled from the API, "Save changes" is enabled only when something changed, "Discard changes" resets, and a short "saved" banner confirms. Leaving a tab, switching organization or opening another ICP with unsaved changes asks for confirmation; closing/reloading the browser tab warns too.
- Organization: the form moved out of `setup/organization/page.tsx` into `components/setup/organization-form.tsx` (shared by onboarding and settings). Errors are now shown per field instead of one message.
- Profile and Brand: if none exists yet, the tab shows the create form (POST); otherwise it edits (PATCH).
- Brand: saved logos, font files and the brand guide are listed with remove buttons; new files are added on save; picking a new guide replaces the saved one.
- ICPs: card grid (name, age range, purchasing power, platforms, first interests), empty state, "New ICP", editor with "All ICPs" back link, and delete with an inline confirmation. ICPs now have a required name in the UI (also in onboarding).
- `hooks/use-settings.ts`: all settings API calls (list orgs, get/save profile, get/save brand, ICP list/create/update/delete, `useLookupOptions` that turns saved codes into picker labels).

### Backend (other contributors' modules, changed at sebi's request: "update everything needed")
- `GET /organizations/`: active organizations of the current user, newest first.
- `GET` and `PATCH /organizations/{id}/profile` (404 `organization_profile_not_found` when none; `market_ids` replaced when sent, cannot be null).
- `GET /brands/organization/{organization_id}` (404 `brand_not_found`) and multipart `PATCH /brands/{brand_id}`: `brand` is `BrandUpdate` JSON (omitted fields kept, plus `remove_logo_asset_ids`, `remove_font_asset_ids`, `remove_brand_guide`); `logo_files` / `font_files` are appended; `brand_guide_file` replaces the guide.
- `GET /icps/?organization_id=` filter; ICPs ordered by `created_at`.
- `GET /industries|countries|languages/lookup?codes=…` and `GET /markets/lookup?ids=…` (max 200): needed to show labels for saved codes.
- Migration `b8e3f1a9c472` (after `c2d9dadfd7dd`): `icp.name` (nullable, 120), `icp.created_at`, `icp.updated_at`; `brand.font_asset_ids` (JSON, backfilled with each organization's font assets). Font files were previously uploaded but never linked to the brand.
- Frontend client regenerated (`npm run api:generate` against the running backend).

## Files touched
- backend/app/alembic/versions/b8e3f1a9c472_settings_editing_fields.py (new)
- backend/app/modules/{organization,organization_profile,brand,icp}/* (models/schemas/service/repository/router as needed)
- backend/app/modules/{industry,country,language,market}/{router,service,repository}.py (lookup)
- frontend/src/app/(protected)/dashboard/settings/page.tsx (new)
- frontend/src/components/settings/{settings-view,settings-ui,organization-settings,profile-settings,brand-settings,icp-settings}.tsx (new)
- frontend/src/components/setup/organization-form.tsx (new), profile-form.tsx, brand-form.tsx, icp-form.tsx
- frontend/src/app/setup/organization/page.tsx
- frontend/src/components/dashboard/sidebar.tsx, account-menu.tsx
- frontend/src/hooks/use-settings.ts (new)
- frontend/src/lib/api/generated/* (regenerated)

## Architectural decisions to raise with Razvan
- All backend additions above are new endpoints/columns in Razvan's modules (schema change + migration). Not reviewed yet.
- `BrandUpdate` is sent as JSON inside a multipart field (same pattern as create), so it is not in the OpenAPI schema; the TS type is hand-written (`BrandUpdatePayload` in `use-settings.ts`).
- Files removed from a brand are only unlinked; the `asset` rows and stored objects stay (no asset delete exists).
- `icp.name` is nullable in the API (old rows have none) but required by the UI.
- Lookup endpoints were added instead of embedding labels in the profile/ICP/org responses, to keep the existing response contracts unchanged.

## Checks
- Backend: `ruff check` (only the pre-existing `users/repository.py` import order remains), `ruff format` on files I wrote, `mypy` on the 8 touched modules: clean. `alembic upgrade head` applied locally (also applied Razvan's pending `c2d9dadfd7dd` product migration).
- API smoke script (36 checks, all pass): list orgs, profile 404/create/get/patch/validation, brand 404/create with logo+font/get/patch (remove logo, add logo, add guide, remove guide and font)/validation/unknown brand, ICP create ×2 with names/list by org/patch (name, clear age)/delete/foreign org 404, all four lookups, org soft delete leaves the list.
- Frontend: `tsc --noEmit` and `eslint src` clean (frontend container).
- Browser (seed admin, 1280×860 and 375×812): open Settings from the sidebar; rename organization and save (picker label updates); profile prefilled, edit + save ("Profile saved."), unsaved-changes guard blocks a tab switch, no prompt after saving; brand prefilled with saved files, remove a font, add a logo, change visual style, save (new logo shown as saved); replace guide then discard restores it; ICP empty state, name validation focuses the field, create two ICPs, edit one, delete the other with confirmation, deleted ICP URL shows "no longer exists"; onboarding organization page still validates; mobile tab bar fits. No console errors besides the expected 404s for a missing profile/brand.

## Limitations / follow-ups
- The browser back/forward buttons skip the unsaved-changes prompt (only in-app navigation and tab close are guarded).
- Logo thumbnails are not shown (file name and size only).
- Test data left in the local DB: org "Settings API Test 2" (soft-deleted), brand/profile edits and ICP "Weekend party-goers (EU)" on "Visual Check Org", uploaded test assets. The organization "asdjahsd" was renamed during the test and renamed back.

## Follow-up: onboarding ICP step accepts several ICPs
- `setup/icp/[organizationId]/page.tsx` now lists the ICPs already saved for the organization, shows the form when there are none, and after each save offers "Add another ICP" or "Finish setup". It uses `useOrganizationIcps` / `useIcpMutations` from `use-settings.ts`; `useOrganizationIcp` / `useSaveIcp` in `use-icp-setup.ts` are now unused by the page (left in place). The layout copy no longer says everything is optional (name is required).
- Checks: `tsc` and `eslint` clean; browser: existing ICP listed, added a second one, list shows 2; the test ICP was deleted afterwards.
