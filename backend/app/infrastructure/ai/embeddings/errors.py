from app.core.exceptions import AppError


class EmbeddingError(AppError):
    """A safe, client-visible embedding service error."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(503, code, message)
