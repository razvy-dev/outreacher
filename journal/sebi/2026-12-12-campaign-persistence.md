# 2026-12-12 — Campaign persistence (multi-step new/edit campaign)

- Contributor: sebi
- Task: no task ID; requested directly by sebi ("save every campaign field the backend can store, split into steps").

## What changed
- The new-campaign page is now a 4-step wizard (`CampaignWizard`):
  1. Details: name, product (from `GET /products/`, empty state links to "Add a product"), objective (ticket sales / awareness / presale). Local only.
  2. Original campaign: source country, source language (pre-filled from the country's default language), original text, optional reference files. **This step saves**: new files go through `POST /assets/` (`kind=reference_ad`), then `POST /campaigns/` (first time) or `PATCH /campaigns/{id}` (afterwards).
  3. Schedule: start/end dates (local only).
  4. Calendar with per-day files/notes/tasks (local only, unchanged).
- Saved campaigns reopen at `/dashboard/campaigns/[campaignId]` (loads `GET /campaigns/{id}`, source labels via the lookup endpoints, file names via `GET /assets/{id}`). After the first save the wizard does `router.replace` to `/dashboard/campaigns/{id}?step=3` (cache seeded with the created campaign), so a reload reopens the campaign instead of creating a duplicate and the sidebar "New campaign" link mounts a fresh wizard. A non-UUID id shows "Campaign not found".
- PATCH sends only changed fields and is skipped when nothing changed (each changed input field appends a new `campaign_input_version`; empty bodies/nulls are 422).
- API errors map to fields: `invalid_source_country`, `invalid_source_language`, `invalid_original_text`, `asset_not_found`; `product_not_found` / `campaign_conflict` / others show as a form message. Uploaded files are remembered per session so a retry never uploads twice.

## Fields persisted vs not
- Persisted: name, product, objective, source country, source language, original text, reference files.
- Not persisted (no backend field): start/end date and the calendar's per-day files, notes and tasks. Page copy says so.

## Files touched
- frontend/src/hooks/use-campaigns.ts (new)
- frontend/src/components/campaigns/{campaign-wizard,campaign-details-form,campaign-source-form}.tsx (new)
- frontend/src/components/campaigns/campaign-form.tsx (now dates only, with Back)
- frontend/src/app/(protected)/dashboard/campaigns/new/page.tsx (uses the wizard)
- frontend/src/app/(protected)/dashboard/campaigns/[campaignId]/page.tsx (new)

## Architectural decisions
- None implemented. Written up for Razvan in `docs/plans/sebi/campaign-schedule-proposal.md` (status: proposed, awaiting decision; it still has to be shared with him): campaign start/end date (and optionally day notes/tasks) have no schema; adding them is a schema change. Until then they live in component state.

## Checks
- `tsc --noEmit`, `eslint src` clean.
- Browser (docker stack, logged-in admin): step-1 validation; product select; country → Romanian auto-selected; file attached; save created the campaign (`GET /campaigns/{id}` returned all fields, `asset_ids` with 1 file, version 1); URL switched to `/dashboard/campaigns/{id}`; reload reopened with all values and the saved file name; saving unchanged did not create a version; editing name + objective + text produced version 2 with assets kept; dates → calendar renders.
- Test campaign and product were deleted afterwards; the uploaded test asset stays in storage (no asset delete endpoint).

## Limitations / follow-ups
- Not exercised in the browser: API error mapping paths (read from the code only) and real multi-MB uploads. No campaign list/reopen entry point in the sidebar yet.
- Dates, notes and tasks are lost on reload.
