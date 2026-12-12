# Mandatory onboarding gate

- Contributor: sebi (assumed from the workspace owner; no task ID assigned).
- Task: after signup, organization, profile, brand and ICP setup are mandatory; the frontend redirects unfinished users to the missing step.

## What changed
- Backend: new module `app/modules/onboarding` with `GET /api/v1/onboarding/status`. It derives progress from existing rows (active organization, profile, brand, at least one ICP) and returns `is_complete`, `next_step` (`organization|profile|brand|icp`) and `organization_id`. If any organization is fully set up the user is complete; otherwise the newest organization decides the next step. Router registered in `app/api/router.py`.
- Frontend: `hooks/use-onboarding.ts` (status query, never cached), `components/auth/require-onboarding.tsx` (redirects to `/setup/organization` or `/setup/{step}/{organizationId}`), applied in `app/(protected)/layout.tsx` inside `RequireAuth`. Login already goes to `/dashboard`, so the gate handles the redirect. `/setup/*` pages are not gated, so users can always finish the steps.

## Files touched
- backend/app/modules/onboarding/{__init__,schemas,service,router}.py, backend/app/api/router.py
- frontend/src/hooks/use-onboarding.ts, frontend/src/components/auth/require-onboarding.tsx, frontend/src/app/(protected)/layout.tsx

## Architectural decisions for Razvan
- New `onboarding` module and endpoint (new API contract). No schema or migration change; the existing `Organization.onboarding_state` column is unused and was deliberately not relied on.
- Status is computed per request (a few small queries). Enforcement is presentation-only; the API does not block other endpoints for incomplete users.

## Checks
- `py_compile` on the new backend files: OK.
- NOT run: `uv run bash scripts/lint.sh`, `tsc`, `eslint`, Playwright. `uv` and Node are not installed on this machine.

## Follow-ups
- Run `npm run api:generate` and replace the hand-written query in `use-onboarding.ts` with the generated `onboardingReadOnboardingStatus` options.
- Verify the flow in the browser (signup, login, redirect through each step, dashboard access after the ICP).
