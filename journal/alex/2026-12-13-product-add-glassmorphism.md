# 2026-12-13 — Remove duplicate `material-canvas` background on `/dashboard/product/add`

- **Contributor:** alex
- **Task:** UI fix on `/dashboard/product/add` (remove dark background rectangle and restore glassmorphism refraction on the product form)

## What changed and why

`DashboardShell` already wraps all `/dashboard/**` routes with `material-canvas`, `material-atmosphere`, `material-refraction-field`, and `<main>`. `AddProductPage` in `frontend/src/app/(protected)/dashboard/product/add/page.tsx` was wrapping its content in a nested `<main className="material-canvas min-h-dvh p-6 sm:p-10">`, which painted an opaque dark `material-canvas` rectangle over the dashboard atmosphere and blocked the warm background glow from refracting through `ProductForm`'s `Section` (`material-glass`) cards.

Removed the nested `<main className="material-canvas min-h-dvh p-6 sm:p-10">` wrapper and used `<div className="mx-auto w-full max-w-3xl space-y-8">` directly, matching `ProductEdit` and other dashboard pages.

## Files touched

- `frontend/src/app/(protected)/dashboard/product/add/page.tsx`
- `journal/alex/2026-12-13-product-add-glassmorphism.md`

## Architectural decisions

None.

## Checks run

- `npx tsc --noEmit` (passed, exit code 0)
- `npm run lint -- src/app/(protected)/dashboard/product/add/page.tsx` (passed, exit code 0)

## Limitations

- Not verified against a live local dev server or deployed Railway URL in a browser.
