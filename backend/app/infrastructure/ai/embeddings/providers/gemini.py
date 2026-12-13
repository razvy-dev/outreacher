import asyncio
import math
from collections.abc import Sequence

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.infrastructure.ai.embeddings.errors import EmbeddingError

_BATCH_SIZE = 100


class GeminiEmbeddingClient:
    """Gemini embeddings adapter with bounded inputs and sanitized provider errors.

    The shared ``EmbeddingClient`` contract does not distinguish documents from
    queries, so a single-text call is treated as a query and multi-text calls as
    documents; callers needing a specific task type can pass ``task_type``.
    """

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimensions: int,
        timeout_s: float,
    ) -> None:
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=int(timeout_s * 1000)),
        )
        self._model = model
        self.dimensions = dimensions

    async def embed(
        self, texts: Sequence[str], *, task_type: str | None = None
    ) -> list[list[float]]:
        if not texts or len(texts) > 256:
            raise EmbeddingError(
                "embedding_input_invalid",
                "Provide between 1 and 256 texts to embed.",
            )
        if any(not text.strip() or len(text) > 20000 for text in texts):
            raise EmbeddingError(
                "embedding_input_invalid",
                "Each text must contain 1 to 20000 characters.",
            )
        resolved_task = task_type or (
            "RETRIEVAL_QUERY" if len(texts) == 1 else "RETRIEVAL_DOCUMENT"
        )

        vectors: list[list[float]] = []
        for start in range(0, len(texts), _BATCH_SIZE):
            batch = list(texts[start : start + _BATCH_SIZE])
            vectors.extend(await self._embed_batch(batch, resolved_task))
        return vectors

    async def _embed_batch(self, batch: list[str], task_type: str) -> list[list[float]]:
        max_retries = 3
        response = None
        for attempt in range(max_retries + 1):
            try:
                response = await self._client.aio.models.embed_content(
                    model=self._model,
                    contents=batch,
                    config=types.EmbedContentConfig(
                        task_type=task_type,
                        output_dimensionality=self.dimensions,
                    ),
                )
                break
            except genai_errors.APIError as exc:
                code = getattr(exc, "code", None)
                if code in (401, 403):
                    raise EmbeddingError(
                        "embedding_provider_auth_failed",
                        "The embedding provider rejected its configured credentials.",
                    ) from exc
                if (code == 429 or (isinstance(code, int) and code >= 500)) and attempt < max_retries:
                    await asyncio.sleep(min(8.0, 1.5 * (2**attempt)))
                    continue
                if code == 429:
                    raise EmbeddingError(
                        "embedding_provider_rate_limited",
                        "The embedding provider is temporarily rate limited.",
                    ) from exc
                raise EmbeddingError(
                    "embedding_provider_error",
                    "The embedding provider could not complete the request.",
                ) from exc
            except Exception as exc:
                if attempt < max_retries:
                    await asyncio.sleep(min(8.0, 1.5 * (2**attempt)))
                    continue
                raise EmbeddingError(
                    "embedding_provider_unavailable",
                    "The embedding provider could not be reached.",
                ) from exc
        assert response is not None

        embeddings = response.embeddings or []
        if len(embeddings) != len(batch):
            raise EmbeddingError(
                "embedding_provider_invalid_response",
                "The embedding provider returned an incomplete response.",
            )
        result: list[list[float]] = []
        for item in embeddings:
            vector = [float(value) for value in (item.values or [])]
            if len(vector) != self.dimensions or not all(
                math.isfinite(value) for value in vector
            ):
                raise EmbeddingError(
                    "embedding_provider_invalid_response",
                    "The embedding provider returned an invalid vector.",
                )
            # Reduced-dimension outputs are not normalized by the API.
            norm = math.sqrt(sum(value * value for value in vector))
            if norm == 0:
                raise EmbeddingError(
                    "embedding_provider_invalid_response",
                    "The embedding provider returned an invalid vector.",
                )
            result.append([value / norm for value in vector])
        return result

    async def aclose(self) -> None:
        await self._client.aio.aclose()
