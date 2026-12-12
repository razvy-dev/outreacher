import asyncio
import logging
import random
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from typing import Protocol

from pydantic import BaseModel

from app.infrastructure.ai.messages.errors import AIError, AIInvalidJSONError, AIRateLimitError, classify
from app.infrastructure.ai.messages.json_utils import parse_json
from app.infrastructure.ai.messages.types import ChatConfig, ChatError, ChatResult, Message, ToolSpec, Usage

logger = logging.getLogger(__name__)

BACKOFF_BASE_S = 0.5
BACKOFF_CAP_S = 30.0

class AIClient(Protocol):
    async def chat(
        self,
        messages: list[Message],
        *,
        config: ChatConfig,
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        response_model: type[BaseModel] | None = None,
        expect_json: bool = False,
    ) -> ChatResult: ...

    async def aclose(self) -> None: ...

class BaseAIClient(ABC):
    def __init__(self, *, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        self._sleep = sleep

    async def aclose(self) -> None:
        """Release the SDK's HTTP resources; must never raise."""
        closer = getattr(getattr(self, "_sdk", None), "close", None)
        if closer is None:
            return
        try:
            await closer()
        except Exception:
            logger.warning("ai client close failed", exc_info=False)

    @abstractmethod
    async def _complete(
        self,
        system: str | None,
        messages: list[Message],
        tools: list[ToolSpec] | None,
        config: ChatConfig,
    ) -> ChatResult:
        """One raw provider call. May raise anything; the base class handles it."""

    async def chat(
        self,
        messages: list[Message],
        *,
        config: ChatConfig,
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        response_model: type[BaseModel] | None = None,
        expect_json: bool = False,
    ) -> ChatResult:
        try:
            return await self._chat(messages, config, system, tools, response_model, expect_json)
        except Exception as exc:
            err = classify(exc)
            logger.warning("ai.chat failed kind=%s model=%s", err.kind, getattr(config, "model", "?"))
            return ChatResult(stop_reason="error", error=err.to_chat_error())

    async def _chat(self, messages, config, system, tools, response_model, expect_json):
        if not messages:
            raise AIError("messages must not be empty")

        wants_json = expect_json or response_model is not None
        history = list(messages)          # copy: never mutate the caller's list
        total = Usage()
        last_error: AIInvalidJSONError | None = None
        result: ChatResult | None = None

        for _ in range(config.max_json_retries + 1):
            result = await self._call_with_retry(system, history, tools, config)
            total = total + result.usage

            if result.tool_calls or not wants_json:
                return result.model_copy(update={"usage": total})

            if result.stop_reason == "max_tokens":
                return result.model_copy(update={
                    "usage": total,
                    "error": ChatError(kind="invalid_json", message="Output truncated at max_tokens"),
                })

            try:
                parsed = parse_json(result.text, response_model)
            except AIInvalidJSONError as exc:
                last_error = exc
                history = [
                    *history,
                    Message(role="assistant", content=result.text or "(empty reply)"),
                    Message(
                        role="user",
                        content=f"Your last reply was not valid JSON ({exc.message}) "
                                "Reply with only the corrected JSON.",
                    ),
                ]
                continue

            return result.model_copy(update={"usage": total, "parsed": parsed})

        return result.model_copy(update={"usage": total, "error": last_error.to_chat_error()})

    async def _call_with_retry(self, system, messages, tools, config) -> ChatResult:
        for attempt in range(config.max_retries + 1):
            try:
                async with asyncio.timeout(config.timeout_s):
                    return await self._complete(system, messages, tools, config)
            except Exception as exc:
                err = classify(exc)
                if not err.retryable or attempt >= config.max_retries:
                    raise err from exc
                delay = self._delay(err, attempt)
                logger.info("ai retry kind=%s attempt=%d delay=%.1fs", err.kind, attempt + 1, delay)
                await self._sleep(delay)
        raise AIError("retry loop exited unexpectedly")

    @staticmethod
    def _delay(err: AIError, attempt: int) -> float:
        if isinstance(err, AIRateLimitError) and err.retry_after_s is not None:
            return min(err.retry_after_s, BACKOFF_CAP_S)
        return min(BACKOFF_CAP_S, BACKOFF_BASE_S * 2**attempt) * random.uniform(0.5, 1.0)
