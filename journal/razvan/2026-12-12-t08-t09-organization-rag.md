# 2026-12-12 — T08/T09 organization embedding RAG

- **Contributor:** razvan
- **Task IDs:** T08/T09; supporting T05 real embedding adapter

## What changed and why

- Added a detailed implementation plan at `docs/plans/razvan/organization-embedding-rag.md`.
- Added organization-scoped knowledge passage/index tables and an Alembic migration. The derived index is rebuilt from current canonical organization, profile, ICP, brand and product/price-tier records, the currently referenced brand guide, and attached `GUIDELINE` assets. Source fingerprints exclude update timestamps; unchanged passages reuse their vectors.
- Added real OpenAI embedding adapter in `backend/app/infrastructure/ai/embeddings/` with model/dimension configuration, bounded inputs, finite vector validation and sanitized provider errors. Grounded answers use the existing configured chat adapter; there is no lexical or fabricated-vector fallback.
- Added explicit authenticated index status/refresh, search and ask endpoints. Retrieval filters by organization before bounded cosine ranking. Refresh is synchronous and explicit. Status/search/ask detect stale sources; source and organization state are rechecked after provider awaits. Search also reloads the retrieved passage IDs and index revision before returning citations. Responses include passage/source/page citations, index freshness, and citation IDs are checked against the retrieved set.
- Added `AssetKind.GUIDELINE`, Markdown and text-based PDF extraction through `poppler-utils`, PDF page locators, source/file/passage limits, and stable errors for unsupported, unreadable, oversized and non-ready files.
- Added the OpenAPI routes to the frontend generated client. Added a no-op Alembic merge revision joining the pre-existing product and market migration heads with the new knowledge migration.

## Files touched

- `backend/app/modules/organization_knowledge/` (models, schemas, repository, service, router)
- `backend/app/infrastructure/ai/embeddings/`
- `backend/app/modules/assets/enums.py`, `backend/app/core/config.py`, `backend/app/main.py`, `backend/app/api/router.py`, `backend/app/alembic/env.py`
- `backend/app/alembic/versions/ab41d72c95e0_add_organization_knowledge_index.py`
- `backend/app/alembic/versions/d81a9e3b4c62_merge_existing_product_and_market_heads.py`
- `backend/Dockerfile`, `backend/.env.example`
- `frontend/src/lib/api/generated/` (six generated files)
- `docs/plans/razvan/organization-embedding-rag.md`
- `journal/razvan/2026-12-12-t05-embedding-adapter.md` (supporting adapter agent) and this journal

## Architectural decisions raised and status

- **Derived storage:** JSON vectors with an exact organization-scoped cosine scan; no pgvector operational dependency. Bounded to 500 passages per organization; revisit if the index grows.
- **Freshness/lifecycle:** synchronous explicit refresh; content fingerprints and revision guards prevent stale results and concurrent old refreshes. Automatic update hooks are not included.
- **Guideline attachment:** `AssetKind.GUIDELINE` assets remain attached until their asset record is deleted. A brand guide is indexed only while referenced by `Brand.brand_guide_asset_id`, so replaced historical guides stop appearing.
- **Provider:** fixed OpenAI embedding adapter defaults to `text-embedding-3-small` with 1536 dimensions. Missing credentials/provider failures return structured errors. Answer generation reuses the configured chat provider.
- **Scope limits:** approved immutable context snapshots, an MCP wrapper, and organization-deletion cleanup remain outside this slice (T10 handoff). The current records are indexed as-is; this does not add approval state.
- **Alembic heads:** the repository already had independent product and market heads. Added and applied a no-op merge revision; no downgrade or data deletion was performed.

## Checks and results

- Focused `ruff check`, `ruff format --check`, `mypy`, and `ty` passed for all touched backend modules; `git diff --check` passed.
- `app.openapi()` generated a 33-path schema; `npm run api:generate` synchronized the frontend generated API files while preserving the existing `http://backend:8000` base URL.
- `alembic heads` reports the single merged head `d81a9e3b4c62`; the manual validator applied it.
- Local PDF parser check against the repository's 11-page guide produced 11 page sections and 36,183 text characters. Manual validator also confirmed Markdown and PDF parsing on synthetic inputs.
- Manual validator confirmed owner status access and eight cross-tenant unauthorized calls across status, refresh, search, and ask; all returned 404. A fresh synthetic Markdown guideline upload reached `ready` after recreating a stale worker container with the Compose-declared shared staging volume.
- The user later authorized sending synthetic test-organization content to OpenAI. A synthetic refresh reached the provider and returned sanitized `embedding_provider_auth_failed`. A boolean-only check inside the backend container confirmed the configured key equals the known `place-your-key-here` placeholder and has no surrounding whitespace; no key value, prefix or length was read or printed. No further provider call was made. Refresh success, search ranking, citations, ask and freshness remain unverified until a valid credential is configured.
- Refreshing a tenant with a failed selected brand-guide asset returned `409 knowledge_guide_not_ready`; this is the documented ready-asset precondition. The clean synthetic organization reached OpenAI and returned the auth failure above.
- Full `uv run bash scripts/lint.sh` could not acquire uncached `types-s3transfer` because DNS/network access is restricted. Direct full-app mypy/Ruff/format/ty reported existing diagnostics outside the touched modules; focused checks on this implementation pass.
- No automated tests were added or run, per repository instructions. Required `git fetch origin` could not update `.git/FETCH_HEAD` because `.git` is read-only.

## Limitations, follow-up, and handoffs

- Re-run refresh/search/ask after configuring a valid OpenAI API key; verify citations and stale-source behavior end to end. Do not copy a secret into chat or logs.
- Add automatic refresh/stale marking to profile, ICP, brand, product and guideline mutation workflows if desired.
- T10 should delete derived passages and index state when an organization is deleted. Future MCP tools should call the same authorized retrieval service.
- The pre-recreation failed upload rows remain failed; the manual validation journal records them. Local test organizations/accounts remain in the development database for follow-up.
- Runtime validation details are recorded in [the manual validation journal](2026-12-12-organization-rag-validation.md); adapter details are in [the T05 adapter journal](2026-12-12-t05-embedding-adapter.md).
