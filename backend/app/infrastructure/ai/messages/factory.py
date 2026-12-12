from typing import Literal, get_args

from anthropic import AsyncAnthropic
from google.genai import Client as GeminiSDK
from google.genai import types as gemini_types
from openai import AsyncOpenAI

from app.infrastructure.ai.messages.base import AIClient
from app.infrastructure.ai.messages.providers.anthropic import AnthropicClient
from app.infrastructure.ai.messages.providers.gemini import GeminiClient
from app.infrastructure.ai.messages.providers.openai import OpenAIClient

Provider = Literal["anthropic", "openai", "gemini"]
PROVIDERS: tuple[str, ...] = get_args(Provider)


def build_client(provider: str, api_key: str) -> AIClient:
    """Build one shared client. Raises ValueError on bad config: call it at startup, not per request.

    SDK-level retries are disabled in every SDK so BaseAIClient owns the only retry policy.
    """
    if not api_key:
        raise ValueError("api_key must not be empty")
    if provider == "anthropic":
        return AnthropicClient(AsyncAnthropic(api_key=api_key, max_retries=0))
    if provider == "openai":
        return OpenAIClient(AsyncOpenAI(api_key=api_key, max_retries=0))
    if provider == "gemini":
        options = gemini_types.HttpOptions(
            retry_options=gemini_types.HttpRetryOptions(attempts=1)
        )
        return GeminiClient(GeminiSDK(api_key=api_key, http_options=options))
    raise ValueError(f"Unknown AI provider {provider!r}; expected one of {PROVIDERS}")
