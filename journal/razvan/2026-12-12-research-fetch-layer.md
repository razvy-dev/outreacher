# 2026-12-12 — T17 phase 2: research fetch layer (Wikipedia) with source records

- Contributor: razvan
- Task: T17 (M3.1, M3.2) — phase 2 of the cross-country interest knowledge pipeline: fetch layer with permitted sources, immutable raw responses, provenance and explicit failures.

## What changed and why

- New module `backend/app/modules/research/` (models, enums, schemas, repository, service, router) plus `backend/app/infrastructure/research/wikipedia.py` adapter.
- **Source of truth for "the source"** (decision with Razvan): Wikipedia/Wikimedia REST APIs for this phase — keyless, permitted, and useful for interest research. A general web-search provider (Tavily/Brave/Serper) will be added later behind the same service once the data shape is reviewed.
- `source_record` table: canonical adapter-resolved URL, adapter `external_key` for re-fetch, title/publisher/language tag, applicability scope fields (`country_code`, `category`) left null by Wikipedia fetches — a language-wiki result is a language proxy, never relabeled a country measurement (spec §6.1). Status lifecycle `found → fetched | unavailable | failed`; `published_at` from the page's last-revision timestamp; `retrieved_at`, `content_hash`.
- `raw_payload` table: immutable append-only rows — request params, adapter version (`wikipedia-rest-v1`), raw JSON response, canonical-JSON SHA-256, permitted excerpt (page extract). Re-fetch appends a new payload and repoints `source_record.latest_payload_id`; old payloads are never mutated (verified: 5 payloads accumulated across repeated fetches of one source).
- `organization_id` on source records: org research stays private to the org (spec §1.1); null reserved for the future platform knowledge pipeline. No unique constraint on (org, url) because NULL-org rows are legal; dedupe is service-level per (organization_id, url).
- Endpoints under `/api/v1/research` (all authenticated, owner-of-org only):
  - `POST /wikipedia/search` — bounded (limit ≤ 10) search, stores candidate `found` records, idempotent per (org, url).
  - `POST /sources/{id}/fetch` — fetches the page summary, stores raw payload, updates record. Provider 404 marks the record `unavailable` and re-raises a typed error.
  - `GET /sources`, `GET /sources/{id}` — org-scoped list/detail with latest payload.
- SSRF/provider safety: only `https://{lang}.wikipedia.org` hosts are ever constructed; language tag validated `^[a-z]{2,3}$`; page key validated (length, no control chars) and percent-encoded; `follow_redirects=False`; 30 s timeout; 512 KB response cap; no arbitrary/model-supplied URLs accepted; provider errors surface as sanitized `AppError`s (`source_unavailable`, `source_not_found`) with no body details.

## Bugs found and fixed during verification

1. `SourceRecordDetail.model_validate(SourceRecordPublic, from_attributes=False)` raised — replaced with dict construction via `model_dump()`.
2. `latest_payload` field was required in the detail schema but absent from `SourceRecordPublic` — made optional.
3. Alembic autogenerate emitted a circular FK problem (`source_record.latest_payload_id → raw_payload.id` vs `raw_payload.source_id → source_record.id`) — resolved by creating `source_record` first, then `raw_payload`, then adding the FK via `op.create_foreign_key`. Also rewrote enum columns to the codebase convention (`native_enum=False`, lowercase values, `source_record_*` names) matching the `enum_column` helper in the models; and stripped spurious autogenerate diffs (brand index, TIMESTAMP type changes on creator/organization_knowledge/organization_profile — same artifacts as phase 1, not applied).

## Files touched

- `backend/app/modules/research/` (new: `__init__`, `enums`, `models`, `schemas`, `repository`, `service`, `router`)
- `backend/app/infrastructure/research/wikipedia.py` (new)
- `backend/app/alembic/versions/110ddd116f0f_add_research_source_and_raw_payload_.py` (new)
- `backend/app/alembic/env.py` (model import), `backend/app/api/router.py` (router registration)
- `frontend/src/lib/api/generated/` (regenerated 6 files via `npm run api:generate`)

## Checks

- Migration applied; `alembic current` = `110ddd116f0f (head)`; single head.
- `ruff check`/`format --check`, `mypy`, `ty` pass on the research module and adapter; `tsc --noEmit` passes in frontend after client regen; `git diff --check` passes.
- Live smoke test (real ro.wikipedia.org): search "Mărfurile de Crăciun" stored 3 found records; fetching "Tren" returned the page summary with Romanian excerpt, content hash, published timestamp; re-fetch appended new payloads; list/detail work.
- Tenant isolation: second user/org cross-fetch returns 404, cross-org list returns 0 records.
- No automated tests per repository instructions.

## Known limitations / follow-ups

- Provider-404 path (status `unavailable`) not exercised live — search only returns valid page keys; needs a synthetic bad-key fixture or direct adapter call.
- Search dedupes per (org, url) only; content-hash-level dedupe of syndicated copies (spec §7) comes with the normalize phase / additional providers.
- `country_code`/`category` scope fields are never populated by the Wikipedia adapter — they will be set by the normalize/observation phase or manual curation.
- Budgets (20 queries/40 pages per run) are not enforced here — they bind to runs (T03) when the knowledge pipeline is wired into one.
- Test user/org rows (`research-test-*@example.com`, "Research Test Org", "Iso Org") remain in the dev database.
- Noted but untouched: an uncommitted edit to `organization_knowledge/service.py` (max_tokens 1200→4096, JSON response-format prompt) exists in the working tree from outside this session.
- Next: phase 3 — normalization (`finding`/`finding_evidence`/`interest_observation`, dedupe on dimensional keys), then phase 4 matching/scoring, and the general web-search provider behind the same service.
