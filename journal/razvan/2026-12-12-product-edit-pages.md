# 2026-12-12 — Product edit pages

- Contributor: razvan
- Task: no task ID; requested directly by razvan ("design individual edit pages for products; clicking a product leads to them"). Follow-up to the earlier sidebar-products handoff where `/dashboard/product/{id}` still 404ed.

## What changed and why

- Added `/dashboard/product/[productId]` as a dynamic product editor route. The existing sidebar product links now open a real page instead of a 404.
- Added `ProductEdit`, a client feature component with loading, retryable load-error, not-found, success, desktop and mobile layouts.
- The editor composition reuses the existing dark material design language: a compact header with base price, the edit form as the primary work surface, and a sticky "Offer snapshot" aside summarizing price, event window, venue and price-tier count.
- Extended `ProductForm` instead of duplicating it: it now supports `create` and `edit` modes, initial values derived from `ProductPublic`, dirty-only saving, and "Discard changes". The create page keeps the original behavior.
- `useUpdateProduct` now writes the returned product into the detail query cache and invalidates the product list, so the summary and sidebar use the latest values immediately after saving.

## Files touched

- `frontend/src/app/(protected)/dashboard/product/[productId]/page.tsx` (new)
- `frontend/src/components/products/product-edit.tsx` (new)
- `frontend/src/components/products/product-form.tsx`
- `frontend/src/hooks/use-products.ts`
- Verification artifacts: `output/playwright/product-edit-desktop.png`, `output/playwright/product-edit-mobile.png`

## Architectural decisions raised to Razvan

- No backend, schema, migration, API-contract or module-boundary changes.
- Ownership note: product CRUD UI is adjacent to Sebi's T06 UI/CRUD ownership, but this was implemented as a direct razvan-requested completion of razvan's existing sidebar-product handoff. No new contract or pattern was introduced beyond reusing Alex's existing product endpoints/hooks/form.

## Checks and Playwright flows run

Frontend checks:

- `npx eslint src/components/products src/hooks/use-products.ts 'src/app/(protected)/dashboard/product/[productId]/page.tsx'` — passed.
- `npm run lint` — passed.
- `npx tsc --noEmit` — passed.
- `npm run build` — passed; build output includes dynamic route `/dashboard/product/[productId]`.
- `git diff --check` for the touched product files — passed.

Browser verification against the running Docker stack, signed in as `admin@example.com`:

- Desktop 1280×860: opened Products in the sidebar, clicked "Browser persistence test product", and reached `/dashboard/product/ea299141-0655-4eaf-87c5-588edcdf394c` with the form prefilled.
- Saved a temporary `Test venue` value; success banner appeared and the Offer snapshot updated. Then cleared the venue and saved again, restoring the original empty state.
- Verified "Save changes" and "Discard changes" are disabled when the form is clean.
- Entered a temporary venue value and discarded it; the original empty value was restored without saving.
- Added a price tier and discarded it; the tier row was removed and the form became clean.
- Visited a random nonexistent product UUID; the page shows "Product not found" rather than a connection error.
- Opened `/dashboard/product/add`; the original create form still renders with "Save product".
- Mobile 375×812: checked the responsive header, price card and stacked form layout.

## Known limitations and follow-ups

- There is no delete control on the edit page; deletion was not part of the request.
- Leaving the page with unsaved edits does not yet show an in-app navigation guard.
- Product price-tier updates continue to use the existing backend replace semantics for the nested tier collection.
- During browser verification the unrelated `GET /api/v1/campaigns/` endpoint repeatedly returned 500 in the local stack; this did not affect the product flow and was left untouched.
