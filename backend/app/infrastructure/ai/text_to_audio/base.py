import asyncio
import logging
import random
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from typing import Protocol

from app.infrastructure.ai.messages.errors import (
    AIError,
    AIRateLimitError,
    AIResponseError,
    classify,
)
from app.infrastructure.ai.text_to_audio.types import SpeechConfig, SpeechResult

logger = logging.getLogger(__name__)

BACKOFF_BASE_S = 0.5
BACKOFF_CAP_S = 30.0


class TextToAudioClient(Protocol):
    async def synthesize(self, text: str, *, config: SpeechConfig) -> SpeechResult: ...

    async def aclose(self) -> None: ...


class BaseTextToAudioClient(ABC):
    def __init__(self, *, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        self._sleep = sleep

    async def aclose(self) -> None:
        """Release the SDK's HTTP resources; must never raise."""
        sdk = getattr(self, "_sdk", None)
        closer = getattr(sdk, "aclose", None) or getattr(sdk, "close", None)
        if closer is None:
            return
        try:
            await closer()
        except Exception:
            logger.warning("tts client close failed", exc_info=False)

    @abstractmethod
    async def _synthesize(self, text: str, config: SpeechConfig) -> bytes:
        """One raw provider call returning mp3 bytes. May raise anything."""

    async def synthesize(self, text: str, *, config: SpeechConfig) -> SpeechResult:
        try:
            audio = await self._synthesize_with_retry(text, config)
        except Exception as exc:
            err = classify(exc)
            logger.warning(
                "tts.synthesize failed kind=%s model=%s", err.kind, config.model
            )
            return SpeechResult(error=err.to_chat_error())
        return SpeechResult(audio=audio, characters=len(text))

    async def _synthesize_with_retry(self, text: str, config: SpeechConfig) -> bytes:
        if not text.strip():
            raise AIError("text must not be empty")
        if len(text) > config.max_chars:
            raise AIError(f"text exceeds {config.max_chars} characters")

        for attempt in range(config.max_retries + 1):
            try:
                async with asyncio.timeout(config.timeout_s):
                    audio = await self._synthesize(text, config)
                if not audio:
                    raise AIResponseError("Provider returned empty audio")
                return audio
            except Exception as exc:
                err = classify(exc)
                if not err.retryable or attempt >= config.max_retries:
                    raise err from exc
                delay = self._delay(err, attempt)
                logger.info(
                    "tts retry kind=%s attempt=%d delay=%.1fs",
                    err.kind,
                    attempt + 1,
                    delay,
                )
                await self._sleep(delay)
        raise AIError("retry loop exited unexpectedly")

    @staticmethod
    def _delay(err: AIError, attempt: int) -> float:
        if isinstance(err, AIRateLimitError) and err.retry_after_s is not None:
            return float(min(err.retry_after_s, BACKOFF_CAP_S))
        backoff: float = min(BACKOFF_CAP_S, BACKOFF_BASE_S * 2**attempt)
        return backoff * random.uniform(0.5, 1.0)
