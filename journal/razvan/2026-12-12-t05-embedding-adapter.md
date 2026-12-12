# 2026-12-12 — T05 embedding adapter support for organization RAG

- **Contributor:** razvan
- **Task ID:** T05 supporting extension for T08/T09 organization RAG.

## What changed and why

- Added `app.infrastructure.ai.embeddings` with an `EmbeddingClient` protocol and cached `get_embeddings_client()` factory.
- Added an OpenAI embeddings adapter using the existing SDK and configured `OPENAI_API_KEY`, model and dimension settings. It validates input bounds and output count, indexes, dimensions and finite vector values. Missing configuration and provider failures return sanitized `AppError` subclasses; no synthetic or lexical fallback is used.
- Files touched: `backend/app/infrastructure/ai/embeddings/`.

## Architectural decisions raised to Razvan and resolution/status

- T05 supporting contract: async `embed(Sequence[str]) -> list[list[float]]`, OpenAI `text-embedding-3-small` by default, 1536 dimensions by default, 30-second request timeout, SDK retries disabled. The RAG service consumes this typed provider contract. **Status:** implemented for the current T08/T09 integration; broader provider selection remains T05 follow-up.

## Checks

- `ruff check backend/app/infrastructure/ai/embeddings` — passed.
- `ruff format --check backend/app/infrastructure/ai/embeddings` — passed.
- `mypy backend/app/infrastructure/ai/embeddings` — passed.
- `git diff --check` — passed.
- `git fetch origin` could not write `.git/FETCH_HEAD` because Git metadata is read-only. Working branch and remote refs were inspected read-only.
- No live provider request was made; no automated tests were added.

## Limitations and handoffs

- Live embeddings require a valid OpenAI API key and network/provider access.
- Timeout is currently fixed at 30 seconds; provider selection/model/dimension compatibility must remain consistent with the persisted index. Changing model or dimensions requires reindexing.
- The main RAG service imports `EmbeddingClient` and `get_embeddings_client` from `app.infrastructure.ai.embeddings`; provider/configuration errors serialize as standard `AppError` responses.
