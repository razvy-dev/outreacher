# 2026-12-12 — Dashboard shell (sidebar + top bar)

- Contributor: sebi
- Task: no task ID in `docs/spec/sebi/sebi-tasks.md`; requested directly by sebi as a UI scaffold, UI shell only

## What changed and why
- `dashboard/layout.tsx` (new): wraps `/dashboard` in `DashboardShell`. Auth is still enforced by `(protected)/layout.tsx`.
- `components/dashboard/dashboard-shell.tsx`: `material-canvas` frame with the same `material-atmosphere` + `material-refraction-field` background layers as `/ui`, with the sidebar on the left and top bar + page content on the right.
- `components/dashboard/sidebar.tsx`: empty, expandable navigation rail (client component, 256px expanded / 72px collapsed, state not persisted; hidden below `md`) with a collapse toggle at the top and a Settings button at the bottom. Uses `material-glass-featured`. Settings has no action yet.
- `components/dashboard/top-bar.tsx`: large search field (does nothing yet; submit is prevented) and the account menu.
- `components/dashboard/account-menu.tsx`: avatar, name/email and a dropdown with **Log out**. Reuses `PickerPopover`, `useCurrentUser` and `useLogout`.
- `dashboard/page.tsx`: reduced to a "Dashboard" heading. The previous "Your account" text and Sign out form moved into the account menu.

## Files touched
- frontend/src/app/(protected)/dashboard/layout.tsx
- frontend/src/app/(protected)/dashboard/page.tsx
- frontend/src/components/dashboard/dashboard-shell.tsx
- frontend/src/components/dashboard/sidebar.tsx
- frontend/src/components/dashboard/top-bar.tsx
- frontend/src/components/dashboard/account-menu.tsx

## Architectural decisions
- None raised. Existing components, hooks and design tokens only. New `components/dashboard/` folder.

## Checks
- `eslint` on the dashboard files and `tsc --noEmit`: both clean.
- Manually in the browser at 1280x800 against the running Docker stack: sidebar, Settings button, search and account dropdown render correctly. Log out was not clicked.
- Browser check caught and fixed: server error from `onSubmit` in a server component (added `"use client"`), search icon overlapping the placeholder (`pl-11!` over `.ui-input` padding), unnamed account button (added `aria-label`).
- No Playwright flow.

## Limitations / follow-ups
- Sidebar is hidden below `md`; there is no mobile navigation yet.
- Settings button and search are placeholders.
- Log out flow not exercised in the browser.
