from app.infrastructure.ai.messages.types import ChatError, ErrorKind


class AIError(Exception):
    """Base for errors raised inside core.ai; converted to ChatError at the chat() boundary."""

    kind: ErrorKind = "unknown"
    retryable: bool = False

    def __init__(self, message: str = ""):
        super().__init__(message)
        self.message = message

    def to_chat_error(self) -> ChatError:
        return ChatError(kind=self.kind, message=self.message, retryable=self.retryable)


class AITransportError(AIError):
    kind = "transport"
    retryable = True


class AIRateLimitError(AIError):
    kind = "rate_limit"
    retryable = True

    def __init__(self, message: str = "", retry_after_s: float | None = None):
        super().__init__(message)
        self.retry_after_s = retry_after_s


class AIAuthError(AIError):
    kind = "auth"


class AIInvalidJSONError(AIError):
    kind = "invalid_json"


class AIResponseError(AIError):
    kind = "bad_response"


def classify(exc: Exception) -> AIError:
    """Last-resort mapping for exceptions the provider adapters did not translate.

    The message never includes str(exc): it may echo prompt content or credentials.
    """
    if isinstance(exc, AIError):
        return exc
    if isinstance(exc, TimeoutError):
        return AITransportError("Request timed out")
    if isinstance(exc, OSError):
        return AITransportError(f"Connection failed ({type(exc).__name__})")
    return AIError(f"Unexpected error ({type(exc).__name__})")
