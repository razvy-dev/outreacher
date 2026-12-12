import math
from collections.abc import Sequence

import openai
from openai import AsyncOpenAI

from app.infrastructure.ai.embeddings.errors import EmbeddingError


class OpenAIEmbeddingClient:
    """OpenAI embeddings adapter with bounded inputs and sanitized provider errors."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimensions: int,
        timeout_s: float,
    ) -> None:
        self._client = AsyncOpenAI(
            api_key=api_key,
            timeout=timeout_s,
            max_retries=0,
        )
        self._model = model
        self.dimensions = dimensions

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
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

        try:
            response = await self._client.embeddings.create(
                model=self._model,
                input=list(texts),
                dimensions=self.dimensions,
                encoding_format="float",
            )
        except openai.AuthenticationError as exc:
            raise EmbeddingError(
                "embedding_provider_auth_failed",
                "The embedding provider rejected its configured credentials.",
            ) from exc
        except openai.RateLimitError as exc:
            raise EmbeddingError(
                "embedding_provider_rate_limited",
                "The embedding provider is temporarily rate limited.",
            ) from exc
        except (openai.APIConnectionError, openai.APITimeoutError) as exc:
            raise EmbeddingError(
                "embedding_provider_unavailable",
                "The embedding provider could not be reached.",
            ) from exc
        except openai.APIStatusError as exc:
            raise EmbeddingError(
                "embedding_provider_error",
                "The embedding provider could not complete the request.",
            ) from exc
        except openai.APIError as exc:
            raise EmbeddingError(
                "embedding_provider_error",
                "The embedding provider returned an invalid response.",
            ) from exc

        if len(response.data) != len(texts):
            raise EmbeddingError(
                "embedding_provider_invalid_response",
                "The embedding provider returned an incomplete response.",
            )

        ordered = sorted(response.data, key=lambda item: item.index)
        if [item.index for item in ordered] != list(range(len(texts))):
            raise EmbeddingError(
                "embedding_provider_invalid_response",
                "The embedding provider returned invalid result indexes.",
            )

        vectors: list[list[float]] = []
        for item in ordered:
            vector = [float(value) for value in item.embedding]
            if len(vector) != self.dimensions or not all(
                math.isfinite(value) for value in vector
            ):
                raise EmbeddingError(
                    "embedding_provider_invalid_response",
                    "The embedding provider returned an invalid vector.",
                )
            vectors.append(vector)
        return vectors

    async def aclose(self) -> None:
        await self._client.close()
