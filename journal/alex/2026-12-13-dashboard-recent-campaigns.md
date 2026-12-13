# 2026-12-13 — Show recent campaigns on `/dashboard`

- **Contributor:** alex
- **Task:** Display the latest generated campaigns on `/dashboard` with clickable links to each campaign page

## What changed and why

Updated `DashboardPage` in `frontend/src/app/(protected)/dashboard/page.tsx` to fetch the organization's campaigns via `useCampaigns()` (which already sorts newest first by `updated_at`) and render a "Recent campaigns" section showing up to 6 recent campaigns as clickable `material-glass` cards linking to `/dashboard/campaigns/[campaignId]`.

Included loading skeleton cards, error notice, empty state with a link to `/dashboard/campaigns/new`, target countries, optional date window, and last updated date.

## Files touched

- `frontend/src/app/(protected)/dashboard/page.tsx`
- `journal/alex/2026-12-13-dashboard-recent-campaigns.md`

## Architectural decisions

None.

## Checks run

- `npx tsc --noEmit` (passed, exit code 0)
- `npm run lint -- src/app/(protected)/dashboard/page.tsx` (passed, exit code 0)

## Limitations

- Not verified against a live local dev server or deployed Railway URL in a browser.
