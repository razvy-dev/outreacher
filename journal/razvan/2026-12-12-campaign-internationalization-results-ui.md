# Campaign internationalization results UI

- Contributor: razvan
- Task: User-directed implementation of the generated campaign data view (no technical task ID). The task owner explicitly assigned this work to Razvan for this request; UI/results ownership otherwise sits with Sebi's T36 area.

## What changed
- Campaign detail routing now recognizes internationalized child campaigns and displays their per-country generation results instead of treating their missing input version as a missing campaign.
- Added a results view with localized headline, body, CTA, language, expandable rationale, market status/error, and localized video preview through the authenticated asset URL endpoint.
- Empty results offer a start-generation action. Pending/running country jobs refresh every three seconds; completed/failed results remain available without continuous polling.
- Added a feature hook for the results query and start-generation mutation. The view looks up readable country names while retaining country codes.

## Files touched
- `frontend/src/components/campaigns/campaign-wizard.tsx`
- `frontend/src/components/campaigns/campaign-internationalization-results.tsx`
- `frontend/src/hooks/use-campaign-internationalization.ts`
- `journal/razvan/2026-12-12-campaign-internationalization-results-ui.md`

## Architectural decisions
- No API, persistence, or generated-client changes. The UI consumes existing campaign, internationalization-results, start, country-lookup, and private asset URL endpoints.
- Ownership handoff: the user directed Razvan to implement this UI despite the contributor task files assigning routine UI/results work to Sebi. No task-file ownership edits were made.

## Checks
- `npx tsc --noEmit` passed.
- ESLint passed for the two new files and the updated campaign wizard.
- `git diff --check` passed.
- `npm run build` was blocked by a Turbopack panic while creating a process/binding a port (`Operation not permitted`). `npx next build --webpack` also failed before compilation because Next could not parse TypeScript's `--showConfig` output. No browser flow was run.

## Limitations and follow-up
- Country retry controls are not exposed because the existing start endpoint queues every non-ready country, which could duplicate active jobs when only one country failed.
- Existing uncommitted changes to the campaign-products migration and campaign-planning/product journals were preserved.
