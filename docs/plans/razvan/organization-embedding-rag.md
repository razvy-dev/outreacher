# Organization embedding RAG implementation plan

**Contributor:** razvan  
**Task ownership:** T08/T09 (M11.4, M11.5, M11.6, M3.7), with the smallest required T05 embedding-provider extension  
**Status:** implementation delivered; provider-backed end-to-end acceptance pending

## Goal

Provide each organization with a private, searchable derived index assembled from its current organization profile fields, ICP records, brand, products/price tiers, selected brand-guide asset, and explicitly attached `GUIDELINE` assets. Guideline uploads accept Markdown or text-based PDF. Use real embeddings to retrieve relevant passages for authenticated organization-scoped search and question endpoints. Return citations that identify the source, passage, and PDF page where available. Canonical records and uploaded assets remain the source of truth.

## Contracts and architectural decisions

1. **Derived index:** Store passages and real embedding vectors in PostgreSQL, keyed by organization and source identity. Do not copy indexed facts back into canonical profile/product/brand records. Rebuilding replaces the organization's derived passages transactionally. Source fingerprints include indexed content and exclude `updated_at`-only noise. Maintain index revision/state and use a revision guard so an older concurrent refresh cannot overwrite newer source content. This slice does not implement immutable approved snapshots or an approval workflow; it indexes the current canonical values.
2. **Embeddings:** Add a narrow embedding provider protocol and a configured real provider using the repository's existing provider configuration conventions. Missing credentials/provider failures return a stable service-unavailable error; no fake or lexical fallback is presented as semantic retrieval. Pin model and dimension in settings and persist model/version with passages. A model/dimension change requires reindexing.
3. **Retrieval:** Use organization filtering in every passage query before similarity ranking. Keep retrieval bounded by question, per-organization source/passage count and input size; return source identity, excerpt and score. This slice uses an exact cosine scan over that organization's stored vectors (appropriate for a small organization index) and avoids making pgvector a deployment prerequisite. Validate vector dimension and finite values on both writes and reads. Check source fingerprints/current source membership before returning retrieval results so changed or deleted sources cannot serve stale facts.
4. **Ingestion:** Compile profile, ICP, brand and product fields deterministically. Index only the currently referenced brand-guide asset plus `GUIDELINE` assets attached to the organization; historical unreferenced brand-guide uploads are excluded. Require ready, organization-owned assets; check size before private storage download; accept only PDF and Markdown; run bounded text extraction off the event loop. Reject unsupported/empty/oversized content with actionable `AppError`s. PDF page locators are stored per passage. Extracted text is indexed as untrusted reference content, not instructions to the model.
5. **Question answering:** Authenticate and authorize against the existing organization owner path. Expose a retrieval/search endpoint as well as an ask endpoint so external agents can directly consume evidence. Ask retrieves the top relevant organization passages, then calls the real configured chat provider with those passages as reference material. Validate citation IDs against returned passages; membership validation does not prove a citation entails the claim. Empty retrieval yields an explicit no-evidence answer. Provider outages fail clearly.
6. **Lifecycle:** Expose authenticated index status and explicit refresh operations. Refresh runs synchronously in the request, in bounded provider batches. There are no automatic update hooks yet; status/search/ask detect changed/deleted sources through fingerprints and exclude stale passages until the user calls refresh. This does not claim organization deletion cleanup beyond existing T10 work.

## Implementation sequence

1. Inspect model, API, asset, storage, AI-provider, migration and Taskiq conventions; confirm exact source fields and available chat-provider config.
2. Implement the embedding adapter contract/config and verified provider request/response parsing.
3. Add organization knowledge source/passage schema and migration, including organization/source indexes, fingerprint, provider/model/dimension and JSON-serialized vector data.
4. Implement deterministic canonical record compilation and bounded PDF/Markdown extraction for ready, organization-owned guide assets.
5. Implement revisioned transactional rebuild/upsert and stale-source removal; return per-source processing status without exposing another tenant's existence.
6. Implement authenticated refresh/status, retrieval/search, and ask endpoints, owner authorization, organization-filtered bounded cosine ranking, grounded answer generation, and source passage citations.
7. Register model metadata and API router, update provider settings/container config if required, regenerate API client only if the existing build environment supports it.
8. Run static checks and manual API flows when services are available; hand endpoint paths and prerequisites to manual validation.
9. Record files, decisions, checks, limitations and handoffs in `journal/razvan/`.

## T05/T08/T09 handoffs

- **Alex / T05 embedding adapter:** this implementation needs the concrete provider adapter boundary, model selection, credentials and error contract. Keep its change small and provider-backed; do not silently use fabricated vectors. If the shared adapter already exists on another branch, integrate its contract instead of duplicating it.
- **Alex / generation consumer:** answer generation uses the existing configured chat adapter; retrieved passages and citation IDs are the only evidence input for this endpoint.
- **Sebi / asset and onboarding:** existing organization and asset APIs remain canonical. `AssetKind.GUIDELINE` means a guideline remains attached and searchable until its asset row is deleted; the current brand guide is included only through `Brand.brand_guide_asset_id`. Future UI can call refresh and display cited answers.
- **T10:** organization deletion must remove all derived passages and vectors. This implementation keeps tenant-scoped rows and documents deletion cleanup as a T10 handoff unless the existing deletion lifecycle provides a safe hook.

## Implemented API and use

All endpoints require the existing `outreacher_session` cookie and organization-owner authorization. Upload guidelines through `POST /api/v1/assets/` with `kind=guideline`, or attach a brand guide through the brand endpoint; wait until upload status is `ready` before refresh.

```bash
curl --cookie 'outreacher_session=<session>' \
  -X POST 'http://localhost:8000/api/v1/organizations/<organization-id>/knowledge/refresh'

curl --cookie 'outreacher_session=<session>' \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is our brand voice?","top_k":5}' \
  'http://localhost:8000/api/v1/organizations/<organization-id>/knowledge/search'

curl --cookie 'outreacher_session=<session>' \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is our brand voice?","top_k":5}' \
  'http://localhost:8000/api/v1/organizations/<organization-id>/knowledge/ask'
```

`GET /api/v1/organizations/{organization_id}/knowledge` reports index status. Search and ask responses surface `index_stale` and the count of excluded stale sources. Ask validates citation IDs against retrieved passages and rechecks source freshness after generation. Citation membership does not prove semantic entailment. No MCP wrapper is implemented; any future wrapper must keep the same tenant checks.

## Acceptance and verification

- Same content produces the same source fingerprint and does not create duplicate passages.
- Updating a source replaces its old passages; removing a source removes its derived passages.
- PDF and Markdown brand guides extract into cited passages; unsupported files and storage/provider errors produce stable errors.
- Two organizations cannot retrieve, refresh, ask about, or cite one another's passages.
- Question responses cite only returned retrieved passage IDs and include source type/title and excerpt.
- Source timestamps alone do not trigger needless re-embedding; stale/deleted canonical sources are excluded before answers are generated; concurrent stale refreshes cannot replace a newer revision.
- Vector entries are capped per organization and malformed, wrong-dimension, NaN, or infinite vectors are rejected.
- Citation membership is validated; semantic entailment is not guaranteed by this slice.
- Missing embedding/chat credentials fail explicitly; no lexical-only or generated-vector fallback.
- Check OpenAPI operation IDs, migration/model registration, static checks, `git diff --check`, and manual requests when PostgreSQL/storage/provider services are available. No automated test files are planned under repository instructions.

## Risks and open constraints

- The plan's JSON vector storage and exact scan are a deliberate small-index choice. If organization indexes grow, adopt pgvector with an explicit migration/deployment decision.
- PostgreSQL JSON does not natively enforce vector dimension. Application validation must reject vectors with the wrong configured dimension.
- PDF extraction requires `poppler-utils` (`pdftotext`) in the backend image and may not recover scanned-image text; scanned PDFs return an explicit no-text error rather than invented content. Manual parser check against the repository's 11-page guide yielded 11 page sections and 36,183 extracted characters.
- The current API is REST only. T05 provides the embedding adapter; a future MCP resource/tool can consume the search/ask service and must preserve the same organization authorization and citation validation.
- Existing asset storage may be unavailable locally without configured S3 credentials; this blocks guide-file retrieval but not canonical-record indexing.
- The initial guide upload failed because the running worker lacked the shared staging mount declared in Compose. The validator recreated the worker; a fresh Markdown `guideline` asset reached `ready`.
- Owner access and eight cross-owner calls across status, refresh, search and ask passed isolation checks; all unauthorized calls returned 404. The user later authorized the synthetic provider check. Refresh reached OpenAI but returned sanitized `embedding_provider_auth_failed`. A safe configuration check against the Compose `backend/.env` setting showed the configured key equals the documented placeholder and contains no surrounding whitespace; no key value was read or printed. No further provider call was made. Refresh success, search ranking, citations, ask, and freshness therefore remain unverified until a valid provider credential is configured. The generated frontend API client is synchronized from the current OpenAPI schema.
