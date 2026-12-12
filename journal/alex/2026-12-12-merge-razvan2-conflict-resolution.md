# 2026-12-12 — Merge `origin/razvan2` into `alex-dev2` & Conflict Resolution

- **Contributor**: `alex`
- **Task**: Resolve merge conflicts and post-merge schema/model integration between `alex-dev2` (`017c9d4`) and `origin/razvan2` (`05770de`).

## What changed and why

1. **`backend/app/api/router.py`**
   - Resolved merge conflict by retaining all 17 API routers from both branches (`product_router` and `campaign_router` from `alex-dev2`; `organization_knowledge_router`, `creators_router`, and `research_router` from `origin/razvan2`).
2. **`backend/app/alembic/env.py`**
   - Added missing `CampaignObjective`, `Campaign`, `CampaignInputAsset`, and `CampaignInputVersion` imports alongside the auto-merged `Creator`, `InterestEntity`/`InterestRoleVersion`/`InterestTerm`, `OrganizationKnowledgeIndex`/`OrganizationKnowledgePassage`, `OrganizationLanguage`, `Product`/`ProductPriceTier`, and `RawPayload`/`SourceRecord` imports (all 29 tables verified in `SQLModel.metadata`).
3. **`backend/app/modules/organization_knowledge/service.py`**
   - Fixed post-merge model incompatibility where `OrganizationKnowledgeService._canonical_sources` referenced removed `product.venue_latitude` and `product.venue_longitude` fields; updated product indexing to use `"venue_address": product.venue_address` (matching migration `1ed0daa19ca4`) and added `"additional_languages"` indexing from `OrganizationLanguage`.
4. **Alembic merge migration (`a9467d78a799`)**
   - Added no-op merge revision `backend/app/alembic/versions/a9467d78a799_merge_research_and_campaign_migration_.py` joining `110ddd116f0f` (`origin/razvan2` research head) and `a8f4c2d9e1b0` (`alex-dev2` campaign head) into a single head.
5. **Frontend OpenAPI client (`frontend/src/lib/api/generated/*`)**
   - Exported the merged FastAPI OpenAPI schema (48 routes across all modules) and regenerated all 6 `@hey-api/openapi-ts` client files (`client.gen.ts`, `index.ts`, `sdk.gen.ts`, `types.gen.ts`, `zod.gen.ts`, `@tanstack/react-query.gen.ts`).

## Files touched

- `backend/app/api/router.py`
- `backend/app/alembic/env.py`
- `backend/app/alembic/versions/a9467d78a799_merge_research_and_campaign_migration_.py` (new)
- `backend/app/modules/organization_knowledge/service.py`
- `frontend/src/lib/api/generated/@tanstack/react-query.gen.ts`
- `frontend/src/lib/api/generated/client.gen.ts`
- `frontend/src/lib/api/generated/index.ts`
- `frontend/src/lib/api/generated/sdk.gen.ts`
- `frontend/src/lib/api/generated/types.gen.ts`
- `frontend/src/lib/api/generated/zod.gen.ts`

## Architectural decisions raised to Razvan

- **`organization_knowledge` alignment with `Product.venue_address` and `OrganizationLanguage`**: Replaced `venue_latitude`/`venue_longitude` with `venue_address` in `OrganizationKnowledgeService._canonical_sources` so knowledge refresh works with the merged `Product` schema, and included `OrganizationLanguage` additional languages (omitted from fingerprints when empty).
- **Alembic head unification**: Created no-op merge revision `a9467d78a799` over `110ddd116f0f` and `a8f4c2d9e1b0`.

## Checks run

- `uv sync --directory backend --locked` — **passed** (`curl-cffi==0.17.1` synced).
- `alembic heads` — **passed** (single head `a9467d78a799 (head)`).
- Verified `SQLModel.metadata.tables` via `app/alembic/env.py` imports — **passed** (29 tables registered).
- `ruff check` & `ruff format --check` on `app/api` and merged modules — **passed**.
- `mypy` on `app/api` and merged modules (55 files) — **passed** (0 issues).
- `ty check` on `app/api/router.py`, `organization_knowledge`, `product`, `campaign`, `organization`, `research`, `country`, `language` — **passed**.
- `frontend`: `OPENAPI_INPUT=/tmp/outreacher_openapi.json npm run api:generate`, `npx tsc --noEmit`, `npm run lint` — **passed** (0 errors/warnings).
- `git diff --check` & conflict-marker grep — **passed** (0 remaining conflict markers).

## Known limitations and follow-ups

- Apply pending migrations from `origin/razvan2` + merge head against the running PostgreSQL container after completing the merge commit (`docker compose run --rm backend bash scripts/prestart.sh` and restart `backend`/`worker`/`scheduler` so Docker `.venv` picks up `curl-cffi` and `poppler-utils` from `backend/Dockerfile`).
