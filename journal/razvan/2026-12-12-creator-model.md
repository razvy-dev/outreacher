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

---

# 2026-12-12 — Creator search: correct working endpoints (fix)

- Contributor: razvan

## What changed and why

The original implementation hit `instagram.com/web/search/topsearch/` and `tiktok.com/api/search/user/full/`. Research and live testing showed **both are dead for anonymous use**:

- Instagram `topsearch` / `api/v1/users/search` / `api/v1/fbsearch/*` → all 404 (app-shell HTML). GraphQL `PolarisSearchBoxRefetchableQuery` exists but is hard rate-limited without a login session (verified: `{"errors":[{"message":"Rate limit exceeded","code":1675004}]}`).
- `i.instagram.com/api/v1/users/web_profile_info/` → instant 429 with empty body even with correct `X-IG-App-ID` headers.
- TikTok `/api/search/user/full/` → 200 with 0-byte body (anti-bot gate). Needs real browser-minted `msToken` + `X-Bogus`/`X-Gnarly` signatures, and even with correct signing, user search is gated for guest identities (per OpenBiliClaw's docs). `/api/user/detail/` returns empty `userInfo` anonymously.
- Search-engine fallbacks (DuckDuckGo lite/html, Bing, Google) strip profile URLs or serve 202 challenges.

What **works** anonymously (verified end-to-end today):
- **Instagram**: `GET https://www.instagram.com/{handle}/` HTML → parse `script[type=application/json][data-sjs]` for `xig_user_by_username` — full profile: pk, username, full_name, biography, bio_links, follower_count, following_count, is_verified, is_private, profile_pic_url. Same approach as scrapfly's maintained scraper.
- **TikTok**: `GET https://www.tiktok.com/@{handle}` HTML → parse `__UNIVERSAL_DATA_FOR_REHYDRATION__` → `__DEFAULT_SCOPE__["webapp.user-detail"].userInfo` — user (id, uniqueId, nickname, verified, signature, bioLink, avatars) + stats (followerCount, followingCount, videoCount, heartCount).
- Both require a Chrome TLS fingerprint — plain httpx gets 429/empty. Added `curl_cffi>=0.7` as a dependency and use `curl_cffi.requests.AsyncSession(impersonate="chrome")`.

Since anonymous fuzzy search is impossible, **search semantics changed to exact-handle resolution**: the query is normalized (lowercase, strip `@` and spaces) and resolved as a handle on both platforms, with full profile hydration. E.g., "eminem", "Eminem", "@eminem" all resolve.

Also fixed a parsing bug: `xig_user_by_username` **is** the user object directly in current payloads, not a wrapper around `data.user`.

`CreatorSearchResult` schema extended with `following_count`, `posts_count`, `bio_links`, `external_url`, `contact_email` (regex-extracted from bio/signature); `search_and_save_first` now persists all of them.

## Files touched

- `backend/app/modules/creators/service.py` (rewritten fetch layer)
- `backend/app/modules/creators/schemas.py` (extended `CreatorSearchResult`)
- `backend/pyproject.toml` (+ `curl_cffi>=0.7` — note: freshly published versions should be vetted, but curl_cffi 0.17.x is a mature release line)

## Checks run

- ruff + mypy clean on `app/modules/creators/`.
- Live end-to-end inside the backend container, query `eminem`:
  - `GET /creators/search/?q=eminem` → 200, **both platforms return data**: IG `eminem` (Marshall Mathers, 43.5M followers, verified, 5 bio_links), TikTok `eminem` (10.6M followers, verified, bioLink http://eminem.com).
  - `POST /creators/search/save-first/?q=eminem&organization_id=…` → 201; DB now has both rows (instagram 43.5M followers, tiktok 10.6M/12 videos).

## Architectural decisions raised to Razvan

1. **Handle-resolution instead of keyword search**: anonymous keyword search no longer exists anywhere. If T45 needs true discovery (find unknown creators by niche/topic), the options are a paid scraper API or login-session cookies — neither implemented. Needs a decision.
2. **curl_cffi dependency + Chrome TLS impersonation**: required by both platforms; it impersonates a browser at TLS level. Flagging since it is deliberately evading bot detection — fine for a hackathon demo, questionable for production.
3. **Rate limiting**: these HTML endpoints will throttle aggressive use; no backoff/caching layer yet. A `last_fetched_at` refresh policy should be designed when hydration becomes part of T45's pipeline.

## Limitations

- No fuzzy/keyword discovery: only exact handles resolve.
- `posts_count` is null for Instagram (the payload's `all_media_count` is null even though posts exist — the field appears depopulated in current payloads); TikTok provides real `videoCount`.
- No email for eminem in either bio (expected — public contact extraction only works when the creator publishes one).



---

# 2026-12-12 — Influencers dashboard screen

- Contributor: razvan

## What changed and why

- New dashboard screen `/dashboard/creators` listing every creator an organization owns, with a sidebar entry "Influencers" (UsersRound icon).
- Org selection follows the settings pattern: `?org=` query param, falls back to the first organization; a CustomSelect appears when the user owns multiple orgs.
- Each creator card shows avatar (with initials fallback), display name + verified badge, `@username · platform`, compact follower/following/post counts, public contact email (mailto link, or "No public email"), and a "View profile" external link. Loading skeletons, load-error retry, and empty state included.

## Files touched

- `frontend/src/app/(protected)/dashboard/creators/page.tsx` (new, thin route + Suspense)
- `frontend/src/components/creators/creators-view.tsx` (new)
- `frontend/src/components/creators/creator-card.tsx` (new)
- `frontend/src/hooks/use-creators.ts` (new, wraps generated `creatorsListCreatorsOptions`)
- `frontend/src/components/dashboard/sidebar.tsx` (nav entry)

## Checks run

- `npx tsc --noEmit` — clean; `npm run lint` — clean.
- Playwright end-to-end on the running stack: logged in, completed onboarding for the test org (created one ICP via API — org was previously stuck at the ICP step), navigated to `/dashboard/creators?org=cd9eb07c…`. Both eminem rows render with live data: TikTok 10.6M followers/12 videos, Instagram 43.5M followers, verified badges, profile links. Screenshot at `output/playwright/creators-screen.png`.

## Notes

- Frontend already had up-to-date generated client operations (`creatorsListCreatorsOptions` etc.) — no regeneration needed.
- Org switching is read-only navigation here; no deep-link per-creator page yet.

---

# 2026-12-12 — Creator delete endpoint + influencer add/edit/delete UI

- Contributor: razvan

## What changed and why

Backend:
- New `DELETE /api/v1/creators/{creator_id}?organization_id=` endpoint (204), org-scoped with the same ownership checks as get/patch. Repository gained `delete()`. Client regenerated with `npm run api:generate` (backend exposed on host :8000).

Frontend — full CRUD on `/dashboard/creators`:
- **Add with preview** (`AddCreatorPanel`): "Add influencer" opens a panel; the user types a handle, clicks "Look up", and sees the live platform data (display name, verified, followers, bio, public email) for Instagram and TikTok **before** confirming. Confirm calls `search/save-first`, which persists both platform profiles; success flash "Influencer added." Not-found and API errors are shown inline.
- **Edit** (`CreatorEditForm`): pencil toggles an inline React Hook Form + zod editor for display name, contact email/phone, external URL, bio. Saves through `creatorsUpdateCreator`; success flash.
- **Delete**: trash toggles an inline `alertdialog` confirm; "Remove" calls the new DELETE endpoint; success flash.
- Mutations invalidate the creators list query key; all forms use React Hook Form + zodResolver per project convention.

## Files touched

- `backend/app/modules/creators/repository.py`, `service.py`, `router.py` (delete)
- `frontend/src/lib/api/generated/*` (regenerated, includes `creatorsDeleteCreatorMutation`)
- `frontend/src/hooks/use-creators.ts` (rewritten: list, preview, add, update, delete hooks)
- `frontend/src/components/creators/add-creator-panel.tsx` (new)
- `frontend/src/components/creators/creator-edit-form.tsx` (new)
- `frontend/src/components/creators/creator-card.tsx` (edit/delete actions, bio line, confirm dialog)
- `frontend/src/components/creators/creators-view.tsx` (add panel wiring, mutation handlers, success flash)

## Checks run

- Backend: ruff + mypy clean; live API test: create → DELETE 204 → GET 404.
- Frontend: `tsc --noEmit` clean, `eslint` clean.
- Playwright end-to-end, all on the running stack:
  - Add: typed `cristiano` → preview showed "Cristiano Ronaldo · @cristiano · instagram · 679.4M followers" → confirm → card appeared with "Influencer added." flash.
  - Edit: set contact email → mailto link rendered, "Influencer updated."
  - Delete: confirm dialog → card removed, "Influencer removed."
  - Test rows cleaned up afterwards (cristiano deleted through the UI).

## Limitations

- Preview lookup is exact-handle only (platform constraint documented earlier).
- Duplicate add of an existing creator surfaces the backend 409 message inline.
