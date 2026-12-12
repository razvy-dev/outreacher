# 2026-12-12 — Creator model + migration (M6 groundwork)

- Contributor: razvan
- Task: groundwork for T45 (M6.1/M6.3) — creator discovery persistence. No assigned task ID beyond M6; model/service/repo/router deferred per request.

## What changed and why

- New module `backend/app/modules/creators/` with `models.py` only (no router/service/repository yet, per request).
- New `Creator` table storing everything publicly extractable from Instagram/TikTok-style search + profile endpoints: platform, external id, username, display name, profile/avatar URLs, bio, external URL, verification/privacy/business flags, category, follower/following/post counts (nullable — never invented per spec), bio links, business address, published contact email/phone, raw provider payload, and timestamps.
- Alembic migration `c5f2a8d1e9b7_add_creator_table.py` (head, down_revision `d81a9e3b4c62`); model registered in `app/alembic/env.py`.

## Files touched

- `backend/app/modules/creators/__init__.py` (new)
- `backend/app/modules/creators/models.py` (new)
- `backend/app/alembic/env.py` (import added)
- `backend/app/alembic/versions/c5f2a8d1e9b7_add_creator_table.py` (new)

## Architectural decisions raised to Razvan

1. **Org scoping**: `creator.organization_id` FK added (same pattern as `asset`), with unique `(organization_id, platform, external_id)`. If creators should be shared globally across orgs, drop the org column and unique on `(platform, external_id)` instead — needs decision before service/repo work.
2. **Platform enum reuse**: reused `app.modules.icp.enums.Platform` (tiktok/instagram/youtube/facebook/other) rather than duplicating. Confirm acceptable cross-module dependency.
3. **`is_paid_ugc_suitable`**: nullable tri-state flag included for T45's "paid-UGC suitability" acceptance; it's an inference field, not raw extraction — flag if scoring should live only in T46.
4. **JSON vs JSONB**: used generic `sa.JSON` for consistency with existing models/migrations (no JSONB in codebase).
5. **Contact fields**: `contact_email`/`contact_phone` hold only publicly published info; no enrichment/scraped private data.

## Checks run

- `uv run python -c "import app.modules.creators.models"` — table columns OK.
- `uv run ruff check` + `ruff format` on module — clean; `mypy` on models.py — clean.
- `uv run bash scripts/lint.sh` — fails only on pre-existing mypy errors in `app/infrastructure/ai/*` (untouched by this change).
- `alembic heads` — single head `c5f2a8d1e9b7`.
- `docker compose run --rm backend uv run alembic upgrade head` — applied; `\d creator` verified columns/indexes/constraints.

## Limitations / follow-ups

- No router/service/repository/schemas yet — next step is creator search ingestion (T45) once the provider decision (unofficial guest endpoints vs paid scraper API vs aggregator) is made.
- `raw_profile` JSONB payload shape is provider-specific; service layer should normalize on write.

---

# 2026-12-12 — Creator repo / service / router + no-auth search

- Contributor: razvan
- Continuation of the creator-model groundwork above.

## What changed and why

- Added `repository.py`, `service.py`, `schemas.py`, `router.py` to `backend/app/modules/creators/` and registered the router in `app/api/router.py`.
- CRUD: `POST /creators/` (create, org-scoped, unique on `(organization_id, platform, external_id)` → 409 on dup), `GET /creators/?organization_id=` (list), `GET /creators/{id}?organization_id=` (get, 404 if not found or cross-org), `PATCH /creators/{id}?organization_id=` (partial update via `model_dump(exclude_unset=True)`).
- External no-auth search: `GET /creators/search/?q=` hits `https://www.instagram.com/web/search/topsearch/` and `https://www.tiktok.com/api/search/user/full/` (no auth) and returns a `CreatorSearchResponse{query, instagram[], tiktok[]}` of `CreatorSearchResult` rows. Network failures / non-200 / non-JSON are logged and returned as empty lists — the endpoint stays 200.
- `POST /creators/search/save-first/?q=&organization_id=` runs the same search and persists the first IG result + first TikTok result for the org (skips already-existing by `(platform, external_id)`; 422 `creator_search_no_results` when both sources returned nothing; 409 when all candidates already existed; returns the first newly-saved `CreatorPublic`).

## Files touched

- `backend/app/modules/creators/repository.py` (new)
- `backend/app/modules/creators/service.py` (new)
- `backend/app/modules/creators/schemas.py` (new)
- `backend/app/modules/creators/router.py` (new)
- `backend/app/api/router.py` (registered `creators_router`)

## Architectural decisions raised to Razvan

1. **Unofficial guest endpoints chosen for the demo**: Instagram `web/search/topsearch` and TikTok `/api/search/user/full` are not official APIs, are rate-limited per IP, and are blocked from datacenter IPs (verified — both return 404/non-JSON from the dev container). The service degrades to empty lists instead of erroring so the endpoint stays usable. This is the option the spec implies ("publicly listed local creators") but it is ToS-gray and brittle; if a paid scraper (Modash/Heepsy/Upfluence) is acceptable, swap the two `_fetch_*` methods and keep the rest of the stack. **Needs Razvan's sign-off before production.**
2. **Profile hydration deferred**: the spec's M6.3 wants full business-contact data, which requires a second per-username `web_profile_info` call. This change only implements *search*; a follow-up `hydrate(creator_id)` method should fetch the profile endpoint and fill `bio_links`/`business_address`/`contact_email`/`contact_phone`/`raw_profile`. Left out to keep this PR scoped to "search + CRUD" as requested.
3. **Auth on search**: both search endpoints require `CurrentUser` (session cookie). Search itself is read-only against external public data, so it could be unauthenticated, but I gated it for consistency with the rest of the API — flag if search should be open.
4. **No background job**: search/save runs synchronously in the request. If we hydrate profiles later, that work should go through Taskiq (post-commit) per the existing pattern.
5. **Timezone-naive `DateTime` columns**: matched existing migrations (`sa.DateTime()` without `timezone=True`); `last_fetched_at` is stored as UTC.

## Checks run

- `uv run ruff check` + `ruff format` on `app/modules/creators/` and `app/api/router.py` — clean.
- `uv run mypy app/modules/creators/` — clean (6 source files, 0 errors).
- `uv run bash scripts/lint.sh` — still fails only on pre-existing mypy errors in `app/infrastructure/ai/*`, untouched.
- `app.openapi()` paths contain `/api/v1/creators/`, `/api/v1/creators/search/`, `/api/v1/creators/search/save-first/`, `/api/v1/creators/{creator_id}` — all 4 routes registered.
- Authenticated end-to-end against the running stack (admin@example.com):
  - `POST /creators/` → 201 with the seeded org.
  - `GET /creators/?organization_id=…` → 200, returns the created row.
  - `GET /creators/{id}?organization_id=…` → 200.
  - `PATCH /creators/{id}?organization_id=…` with `{bio, contact_email}` → 200, fields updated.
  - Duplicate `POST /creators/` with same `(platform, external_id)` → 409 `creator_already_exists`.
  - `GET /creators/search/?q=nasa` → 200 `{query, instagram:[], tiktok:[]}` (endpoints block the datacenter IP — expected).
  - `POST /creators/search/save-first/?q=nasa&organization_id=…` → 422 `creator_search_no_results` (sources empty).
- Test row cleaned up: `DELETE FROM creator WHERE external_id='12345'`.

## Limitations / follow-ups

- The two no-auth endpoints do not return usable data from datacenter IPs; local dev / prod will need either residential-proxy egress or a paid scraper wrapper.
- `CreatorUpdate` allows updating `external_id`/`username`/`platform` indirectly only via `CreatorCreate`; update schema deliberately excludes those identity fields.
- No tests written per AGENTS.md ("Do not write automated tests for implementation tasks").

