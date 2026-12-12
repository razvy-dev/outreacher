from collections.abc import Sequence
from typing import Protocol


class EmbeddingClient(Protocol):
    """Provider-backed text embedding contract used by retrieval services."""

    async def embed(self, texts: Sequence[str]) -> list[list[float]]: ...
