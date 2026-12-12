# Meilisearch search over products and campaigns

- Contributor: sebi (inferred from branch `sebi-new` and the existing `journal/sebi/` entries; not named explicitly in the request)
- Task ID: none. Requested directly by the user ("search through products and campaigns using Meilisearch"). Not listed in `docs/spec/sebi/sebi-tasks.md`.

## What changed and why

Added typo-tolerant search over an organization's products and campaigns, backed by the Meilisearch service that T55 already provisions in `compose.yaml`.

Backend
- `GET /api/v1/search/?q=&limit=` (default 5, max 20 per type) returns `{query, products[], campaigns[]}`. Hits come back as the normal `ProductPublic` / `CampaignPublic` payloads.
- `POST /api/v1/search/reindex` rebuilds the current organization's documents from Postgres.
- Meilisearch is used only to rank and return ids. Each hit is re-loaded from Postgres through `ProductService.get` / `CampaignService.get`, scoped to the organization. Stale documents (deleted rows) drop out.
- Two indexes, `products` (name, description, venue, venue_address) and `campaigns` (name, latest `original_text`). Both have `organization_id` as a filterable attribute, and every query carries `organization_id = "<uuid>"`.
- Product and campaign create/update/delete now sync the index after the DB commit. This is best-effort: if Meilisearch is down the write still succeeds and a warning is logged.
- The first search per organization per process backfills that organization's existing rows, so no migration or startup script is needed.
- If Meilisearch is unreachable, search returns `503 search_unavailable`.
- Uses `httpx` (already a dependency) rather than the `meilisearch` SDK, so `uv.lock` is unchanged.
- New settings: `MEILISEARCH_URL` (default `http://meilisearch:7700`), `MEILISEARCH_API_KEY` (optional), `MEILISEARCH_TIMEOUT_SECONDS` (default 5).

Frontend
- The top-bar search input was a non-functional placeholder. It is now `SearchBox`, with a debounced query (250 ms) and a results popover grouped into Campaigns and Products.
- Campaign hits link to `/dashboard/campaigns/{id}`. There is no product detail page yet, so product hits are shown but not linked.
- Regenerated the hey-api client (`npm run api:generate`), which adds `searchSearch` and `searchReindexSearch`.

## Files touched

Backend
- New: `backend/app/infrastructure/search/{__init__,client,indexer}.py`
- New: `backend/app/modules/search/{__init__,router,service,schemas}.py`
- Edited: `backend/app/core/config.py`, `backend/app/api/router.py`
- Edited: `backend/app/modules/product/service.py`, `backend/app/modules/campaign/service.py` (index hooks only)

Frontend
- New: `frontend/src/hooks/use-search.ts`, `frontend/src/components/dashboard/search-box.tsx`
- Edited: `frontend/src/components/dashboard/top-bar.tsx`
- Regenerated: `frontend/src/lib/api/generated/*`. Note that this also folds in the uncommitted `short` schema changes already present in the working tree.

`compose.yaml`: only the Meilisearch healthcheck URL changed, `localhost` -> `127.0.0.1` (see below).

## Architectural decisions raised to Razvan

Status for all: **pending, implemented ahead of confirmation because the user asked for the feature directly. Please confirm or redirect.**
1. `technical-spec.md` (Search row) says Meilisearch "is not required for campaign search", and T55 says provisioning "does not include application search integration". This change makes the app depend on it for the search box (not for CRUD).
2. New module boundary: `app/infrastructure/search/` (client + indexer), plus `app/modules/search/`. `ProductService` and `CampaignService` now import `app.infrastructure.search.indexer`.
3. Sync, in-request indexing after commit instead of a Taskiq task. Chosen to avoid worker/scheduler wiring; the tradeoff is up to the 5 s client timeout added to a write when Meilisearch is hung.
4. Tenant isolation is enforced by a mandatory `organization_id` filter in the backend, not by Meilisearch tenant tokens. This is safe only while the API is the sole Meilisearch client. In dev there is no master key and port 7700 is published to the host; production needs `MEILI_MASTER_KEY` plus `MEILISEARCH_API_KEY`.
5. New public API contract (`/search/`, `/search/reindex`) and a regenerated OpenAPI client.

## Checks run

Manual only, per `AGENTS.md`; no automated tests were written. Run against the live compose stack with a real session:
- `ruff check`, `ruff format --check`, `ty check` on touched backend paths: pass. `mypy app` reports 24 errors, all in `app/infrastructure/ai/**` and already present; none in touched files.
- Frontend: `tsc --noEmit` clean; `eslint` clean on the new hook and dashboard components.
- Search for a typo (`festivl`) finds "Untold Festival 2027"; campaign text search (`technno`) finds the campaign; venue search finds the product.
- Renaming/changing a campaign and a product re-ranks results (old terms no longer match, new ones do). Deleting a campaign removes it from results.
- Empty query returns empty lists.
- Isolation: the same Meilisearch query filtered by a foreign organization id returns 0 hits. **Not tested with a real second organization/user through the API.**
- Backfill: dropped both indexes, restarted the backend, searched again; the existing product was re-indexed and found.
- Outage: stopped Meilisearch. A product PATCH still returned 200, search returned 503 `search_unavailable`, and search worked again after the restart.
- **The new search popover has not been exercised in a browser.** I could not sign in to the in-app browser from this session, so only the type-check, lint and the API behaviour above are verified.

## Known limitations and follow-ups

- A write made while Meilisearch is down is not indexed until `POST /search/reindex` is called (or the backend restarts and the org is next searched).
- Products have no detail page, so product hits are not clickable. A link target is a follow-up for whoever builds one.
- Products with campaigns referencing them: product delete behaviour is unchanged by this work.
- Meilisearch healthcheck fixed in `compose.yaml` (`wget` to `localhost` resolved to `::1` while the server listens on IPv4, so the container was always `unhealthy`). Now reports `healthy`; indexes and data survived the container recreate. This touches T55 (Razvan's) and the file already had uncommitted edits, which were preserved. The backend still does not `depends_on` Meilisearch.
- Demo data left in the local dev DB (superuser's organization): product "Untold Festival 2027" and campaign "Early Bird Summer Push". Delete via the API if unwanted.
