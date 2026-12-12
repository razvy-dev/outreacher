# 2026-12-12 — T06 organization setup layout (partial)

- Contributor: sebi
- Task: T06 (M11.1/M11.2), UI shell only

## What changed and why
- `setup/organization/layout.tsx`: wraps the route in `RequireAuth` (redirects to `/login` when the current-user query returns 401) with a page shell and heading.
- `setup/organization/page.tsx`: placeholder form (name, website, industries). `onSubmit` only calls `preventDefault`; nothing is sent anywhere.

- `components/inputs/industry-multi-select.tsx`: searchable, paginated multi-select for industries; selected codes are posted as hidden `industries` fields.
- `hooks/use-organization-setup.ts`: all calls to the industries list/search endpoints (debounced search, "show more" pagination).
- `utils/debounce.ts`: generic `debounce` helper with `cancel()`.

## Files touched
- frontend/src/app/setup/organization/layout.tsx
- frontend/src/app/setup/organization/page.tsx
- frontend/src/components/inputs/industry-multi-select.tsx
- frontend/src/hooks/use-organization-setup.ts
- frontend/src/utils/debounce.ts

## Architectural decisions
- None raised. Route lives outside the `(protected)` group, so the layout applies `RequireAuth` directly (existing component, no new pattern).

## Checks
- Manually in the browser: industries search and multi-select work after running `alembic upgrade head` and the industry seeder in the backend container. eslint/tsc not run (no Node in agent shell). No Playwright flow.

## Limitations / follow-ups
- Selected industries are not persisted: no organization-to-industry endpoint exists yet (needs Razvan's T01 contract). New `src/utils` folder introduced.
- Form is not wired to the API, has no validation, and fields are placeholders pending T01 schemas from Razvan.
