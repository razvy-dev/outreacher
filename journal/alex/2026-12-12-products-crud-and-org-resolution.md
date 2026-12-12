# 2026-12-12 — Auto-resolve active organization, Product CRUD API, and `/dashboard/product/add`

- **Contributor**: `alex`
- **Task**: User-requested feature slice:
  1. Auto-resolve `organization_id` from the authenticated user's session on setup and product endpoints.
  2. Implement `product` repository, service, schemas, and router CRUD (`POST`, `GET` list/detail, `PATCH`, `DELETE`) including `ProductPriceTier`.
  3. Build `/dashboard/product/add` page and form following the frontend architecture.

## What changed and why

### Backend — organization auto-resolution
- Added `OrganizationRepository.get_active_for_user(user_id)` returning the latest active organization (`deletion_state == ACTIVE`, ordered by `created_at desc, id desc`).
- Added `OrganizationService.get_current_for_user(current_user)` and `OrganizationService.resolve_for_user(organization_id, current_user)` so endpoints can automatically infer the active organization when `organization_id` is omitted while still validating explicit IDs when provided.
- Added `CurrentOrganization` FastAPI dependency in `backend/app/api/deps.py`.
- Added `GET /organizations/me` on `organization/router.py` (before `/{organization_id}`) and `POST /organizations/profile` on `organization_profile/router.py` (keeping `POST /organizations/{organization_id}/profile` for backward compatibility).
- Made `organization_id` optional in `BrandCreate`, `ICPCreate`, and `POST /assets/` form upload; services resolve the active organization automatically when omitted. Extracted `BrandFields` so `BrandPublic.organization_id` remains non-null without violating strict typing (`ty check`).

### Backend — `product` CRUD module
- Added `schemas.py` (`ProductPriceTierCreate`, `ProductPriceTierPublic`, `ProductFields`, `ProductCreate`, `ProductUpdate`, `ProductPublic`, `ProductsPublic`) matching `Product` and `ProductPriceTier` constraints (non-negative EUR `Decimal(12, 2)`, ordered event/tier dates, valid lat/lng ranges).
- Added `repository.py` (`ProductRepository`) scoped by `organization_id`, with batch price-tier loading (`get_price_tiers_for_products`) to avoid N+1 queries on list endpoints and explicit tier cleanup on replace/delete.
- Added `service.py` (`ProductService`) enforcing trimmed required fields, nullable optional clears on `PATCH`, merged event date ordering, and `IntegrityError` -> `409 product_conflict`.
- Added `router.py` (`/products`, tag `["products"]`) using `CurrentOrganization` (`GET /products/`, `POST /products/`, `GET /products/{product_id}`, `PATCH /products/{product_id}`, `DELETE /products/{product_id}`) and registered it in `backend/app/api/router.py`.

### Frontend — OpenAPI sync, setup hooks, and `/dashboard/product/add`
- Exported FastAPI OpenAPI schema and regenerated `frontend/src/lib/api/generated/` via `npm run api:generate`.
- Updated `use-profile-setup.ts`, `use-brand-setup.ts`, and the `setup/{profile,brand,icp}/[organizationId]` pages so setup requests no longer need to pass `organization_id` manually.
- Added `frontend/src/hooks/use-products.ts` (`useCurrentOrganization`, `useProducts`, `useProduct`, `useCreateProduct`, `useUpdateProduct`, `useDeleteProduct`).
- Added `frontend/src/components/products/product-form.tsx` using React Hook Form (`useForm`, `useFieldArray`) + Zod (`zodResolver`) and existing UI primitives (`Section`, `Field`, `Input`, `Textarea`, `DateInput`, `Button`, `FieldError`) covering product details, optional event/venue fields, and dynamic EUR price tiers.
- Added `frontend/src/app/(protected)/dashboard/product/add/page.tsx` (protected by `(protected)/layout.tsx`) with loading, missing-organization, error, and saved states, plus an "Add product" link on `/dashboard`.

## Files touched

### Backend
- `backend/app/api/deps.py`
- `backend/app/api/router.py`
- `backend/app/modules/organization/repository.py`
- `backend/app/modules/organization/service.py`
- `backend/app/modules/organization/router.py`
- `backend/app/modules/organization_profile/router.py`
- `backend/app/modules/brand/schemas.py`
- `backend/app/modules/brand/service.py`
- `backend/app/modules/icp/schemas.py`
- `backend/app/modules/icp/service.py`
- `backend/app/modules/assets/router.py`
- `backend/app/modules/product/schemas.py` (new)
- `backend/app/modules/product/repository.py` (new)
- `backend/app/modules/product/service.py` (new)
- `backend/app/modules/product/router.py` (new)

### Frontend
- `frontend/src/lib/api/generated/*` (regenerated via `@hey-api/openapi-ts`)
- `frontend/src/hooks/use-profile-setup.ts`
- `frontend/src/hooks/use-brand-setup.ts`
- `frontend/src/hooks/use-products.ts` (new)
- `frontend/src/app/setup/profile/[organizationId]/page.tsx`
- `frontend/src/app/setup/brand/[organizationId]/page.tsx`
- `frontend/src/app/setup/icp/[organizationId]/page.tsx`
- `frontend/src/app/(protected)/dashboard/page.tsx`
- `frontend/src/app/(protected)/dashboard/product/add/page.tsx` (new)
- `frontend/src/components/products/product-form.tsx` (new)

## Architectural decisions raised to Razvan

- **Active organization auto-resolution (`CurrentOrganization`)**: Because `organization.user_id` is currently non-unique, `get_active_for_user` selects the most recently created `ACTIVE` organization (`created_at desc, id desc`). If multi-organization switching is introduced later, `get_current_organization` can be extended to read a selected-org header/cookie with this lookup as default.
- **Backward-compatible setup contract updates**: `POST /organizations/profile` was added alongside `POST /organizations/{organization_id}/profile`, and `organization_id` became optional on `BrandCreate`, `ICPCreate`, and `POST /assets/` so existing callers continue working while frontend setup relies on backend resolution.
- **Nested `price_tiers` on `Product` CRUD**: `POST /products/` and `PATCH /products/{product_id}` accept optional `price_tiers` (`list[ProductPriceTierCreate]`) and replace tiers atomically inside the same transaction; `GET` responses return ordered `price_tiers`.

## Checks run

- Backend (`backend/`):
  - `uv run mypy app/api app/modules/organization app/modules/organization_profile app/modules/brand app/modules/icp app/modules/assets app/modules/product` — **passed** (0 issues across 43 files).
  - `uv run ty check ...` on the same modules — **passed**.
  - `uv run ruff check ...` and `uv run ruff format --check ...` on all touched files — **passed**.
  - Verified FastAPI OpenAPI generation (`app.openapi()`) includes all expected `/api/v1/products/*`, `/api/v1/organizations/me`, and `/api/v1/organizations/profile` routes.
- Frontend (`frontend/`):
  - `OPENAPI_INPUT=... npm run api:generate` — **passed**.
  - `npx tsc --noEmit` — **passed** (0 errors).
  - `npm run lint` (`eslint`) — **passed** (0 errors/warnings).
  - `npm run build` (`next build`) — **blocked by sandbox environment only** (offline Google Fonts fetch for `Geist Mono` / `Manrope` and Turbopack loopback worker socket `EPERM`).
- `git diff --check` — **passed**.

## Known limitations and handoffs

- `git fetch origin` could not write `.git/FETCH_HEAD` inside the sandbox.
- Live DB + Playwright end-to-end verification against a running backend/frontend stack was not run in this offline sandbox; run `alembic upgrade head` (for `c2d9dadfd7dd`) and smoke-test `/dashboard/product/add` once the local stack is running.
- Product list / edit / delete UI screens under `/dashboard/product` are not built yet; the corresponding hooks (`useProducts`, `useProduct`, `useUpdateProduct`, `useDeleteProduct`) and backend endpoints are ready for Sebi/future dashboard work.
