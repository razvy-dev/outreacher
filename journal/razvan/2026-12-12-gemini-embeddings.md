# Gemini embeddings provider (2026-12-12)

OpenAI key returns 401, breaking knowledge retrieval (N05) and interest role embeddings (N08).

- Added `app/infrastructure/ai/embeddings/providers/gemini.py` (gemini-embedding-001, output_dimensionality=1536, L2-normalised, batches of 100, 30s timeout, RETRIEVAL_QUERY for single text / RETRIEVAL_DOCUMENT otherwise, sanitized EmbeddingError codes).
- `factory.py` picks provider via `EMBEDDING_PROVIDER` (openai default | gemini); `GEMINI_EMBEDDING_MODEL` setting.
- `config.py`: model validator overwrites `OPENAI_EMBEDDING_MODEL` with the Gemini model when provider=gemini, so unmodified modules (organization_knowledge, interests, evidence_services) stamp/compare the real model name; mixed-provider vectors are stale. Added `EMBEDDING_MODEL`/`EMBEDDING_DIMENSIONS` property aliases. No module code touched.
- `backend/.env`: `EMBEDDING_PROVIDER=gemini`.
- `backend/scripts/reindex_embeddings.py`: in-process refresh of interest roles + demo org knowledge, then sample search and match.
- Result: 20 roles and 19 passages (15 sources) now `gemini-embedding-001`/1536.
