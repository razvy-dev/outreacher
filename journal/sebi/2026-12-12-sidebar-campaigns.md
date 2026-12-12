# 2026-12-12 — Sidebar "Campaigns" dropdown

- Contributor: sebi
- Task: no task ID; requested directly by sebi ("dropdown in the sidebar listing all campaigns by name").

## What changed
- The sidebar's "New campaign" link is now a "Campaigns" disclosure dropdown (`CampaignsMenu`). Open, it lists "+ New campaign" and one link per campaign (`/dashboard/campaigns/{id}`), newest-updated first, with Loading / error / empty lines.
- Active state is per item; the group starts open on any `/dashboard/campaigns*` route.
- In the collapsed rail, clicking the Campaigns icon expands the sidebar and opens the list (names do not fit in the rail).
- The nav is `min-h-0` and the list `overflow-y-auto`, so many campaigns do not push Settings/Collapse off screen.
- New `useCampaigns()` hook (GET /campaigns/, `select` unwraps `data` and sorts by `updated_at`). It uses the same query key the create/update hooks already invalidate, so saved campaigns appear without a reload.
- Resolves the follow-up "No campaign list/reopen entry point in the sidebar yet" from 2026-12-12-campaign-persistence.md.

## Files touched
- frontend/src/components/dashboard/dashboard-shell.tsx (`overflow-hidden` → `overflow-clip`)
- frontend/src/components/dashboard/sidebar.tsx
- frontend/src/hooks/use-campaigns.ts

## Sidebar scroll fix
- `material-canvas` used `overflow-hidden`, which is still a scroll container; the 120rem decorative atmosphere made it scrollable, and focus/scroll-into-view in the wizard scrolled it (338px), pushing the sticky sidebar off-screen. Switched to `overflow-clip` (same visual clipping, not scrollable).
- Verified: `scrollTop = 338` now stays 0; sidebar stays at top 16px; with 2500px extra content the window scrolls (sticky sidebar stays at 16px) and there is no horizontal scroll. `tsc` and `eslint` clean.

## Architectural decisions
- None.

## Checks
- `tsc --noEmit` and `eslint src` clean (Node 22 from nodejs.org, checksum-verified, unpacked in a temp folder; not installed system-wide).
- Browser (running docker stack, admin session): empty state; with 2 API-created test campaigns the list shows both newest-first, long name truncates, click opens the campaign, active item highlighted; collapsed rail → Campaigns icon expands the sidebar and opens the list. Test campaigns and product were deleted afterwards.
- Wizard flow (UI): creating a campaign appears in the list immediately (no reload); renaming it in the wizard updates the list entry immediately; "+ New campaign" from a saved campaign opens an empty wizard; Dashboard/Settings links keep correct active state; the dropdown toggles closed/open.
- 16 campaigns: the list scrolls inside the sidebar, Settings and Collapse stay visible. Below 768px the sidebar is hidden (existing behaviour). All test data deleted afterwards (0 campaigns left).
- Observed during testing (pre-existing, not caused by the dropdown): the `material-canvas` root was scrolled programmatically (scrollTop 338) after a wizard step change, pushing the sidebar partly off-screen. Fixed, see "Sidebar scroll fix" above.

## Limitations
- The sidebar is `hidden md:flex`; there is no mobile nav, so the dropdown is desktop-only.
