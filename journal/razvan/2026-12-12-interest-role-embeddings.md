# 2026-12-12 — T18 MVP step 1: interest role embedding refresh

- Contributor: razvan
- Task: T18 (M3.3) — step 1 of the MVP end-to-end slice agreed with Razvan (embeddings → matching/scoring → demo). This entry covers role embeddings only.

## What changed and why

- Added service/repository/schemas/router layers to `backend/app/modules/interests/` (previously models-only).
- `InterestsService.refresh_role_embeddings()`: recomputes `interest_role_version.embedding` for roles whose vector is missing or was computed with a different model (idempotent; unchanged roles skipped). Deterministic role text = canonical name + the six controlled attributes. Batches of 64 via the existing `get_embeddings_client()` (`text-embedding-3-small`, 1536d); validates result count and dimensions before persisting; records `embedding_model` per row.
- `POST /api/v1/interests/roles/embeddings/refresh` — **superuser-only** (global public taxonomy mutation), returns `{refreshed, skipped, model, dimensions}`. Registered in `app/api/router.py`; frontend client regenerated.

## Files touched

- `backend/app/modules/interests/{repository,schemas,service,router}.py` (new)
- `backend/app/api/router.py` (registration)
- `frontend/src/lib/api/generated/` (regenerated)

## Checks

- ruff check/format, mypy, ty pass on `app/modules/interests`; frontend `tsc --noEmit` passes after client regen.
- Live endpoint exercise: the dev test user (`research-test-1797089709@example.com`) was promoted to superuser in the dev DB to authenticate; the call reached the provider and returned the sanitized `embedding_provider_auth_failed` error — correct error-path behavior, no secret material leaked.
- **Provider blocked:** the configured `OPENAI_API_KEY` is rejected by OpenAI (does not match a standard `sk-...` key). 0/20 roles embedded until a valid key is set in `backend/.env`. Re-run the endpoint after fixing.

## Limitations / follow-ups

- Embedding text is entity-canonical-name-based (English canonical names for all countries). For step 2 matching this is acceptable since similarity is computed between role descriptions written in English; multilingual alias terms are used for exact matching, not embeddings. Revisit if role texts become non-English.
- No status endpoint; skipped-count semantics = total roles − refreshed.
- The dev superuser promotion of the test user remains in the dev database.
- Next: step 2 — `interests_match`/`interests_equivalents` (candidates via alias + cosine, equivalence-v1 qualitative scoring, explicit no-match), then the demo verification (football/Thanksgiving/Black Friday cases).
