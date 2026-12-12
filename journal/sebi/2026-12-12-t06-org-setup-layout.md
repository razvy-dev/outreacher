# 2026-12-12 — T06 organization setup layout (partial)

- Contributor: sebi
- Task: T06 (M11.1/M11.2), UI shell only

## What changed and why
- `setup/organization/layout.tsx`: wraps the route in `RequireAuth` (redirects to `/login` when the current-user query returns 401) with a page shell and heading.
- `setup/organization/page.tsx`: placeholder form (name, website, industry, product, ICP). `onSubmit` only calls `preventDefault`; nothing is sent anywhere.

## Files touched
- frontend/src/app/setup/organization/layout.tsx
- frontend/src/app/setup/organization/page.tsx

## Architectural decisions
- None raised. Route lives outside the `(protected)` group, so the layout applies `RequireAuth` directly (existing component, no new pattern).

## Checks
- eslint and tsc on the frontend (see results in the task report). No Playwright flow run.

## Limitations / follow-ups
- Form is not wired to the API, has no validation, and fields are placeholders pending T01 schemas from Razvan.
