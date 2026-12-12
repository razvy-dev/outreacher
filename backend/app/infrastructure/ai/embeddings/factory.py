from functools import lru_cache

from app.core.config import settings
from app.infrastructure.ai.embeddings.errors import EmbeddingError
from app.infrastructure.ai.embeddings.providers.openai import OpenAIEmbeddingClient


@lru_cache(maxsize=1)
def get_embeddings_client() -> OpenAIEmbeddingClient:
    """Return the configured OpenAI client or fail without a mock fallback."""
    if settings.OPENAI_API_KEY is None:
        raise EmbeddingError(
            "embedding_provider_not_configured",
            "Set OPENAI_API_KEY to enable organization knowledge retrieval.",
        )
    if settings.OPENAI_EMBEDDING_DIMENSIONS <= 0:
        raise EmbeddingError(
            "embedding_configuration_invalid",
            "OPENAI_EMBEDDING_DIMENSIONS must be positive.",
        )
    return OpenAIEmbeddingClient(
        api_key=settings.OPENAI_API_KEY.get_secret_value(),
        model=settings.OPENAI_EMBEDDING_MODEL,
        dimensions=settings.OPENAI_EMBEDDING_DIMENSIONS,
        timeout_s=30,
    )
