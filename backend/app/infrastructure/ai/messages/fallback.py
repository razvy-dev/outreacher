"""Rate-limit fallback across models of one provider.

Free-tier provider quotas are per model. When the primary model answers with a
rate-limit error, the same request is retried once on each configured fallback
model in order. ``last_model`` reports which model produced the latest result so
callers can persist accurate provenance.
"""

from __future__ import annotations

import logging

from pydantic import BaseModel

from app.core.config import settings
from app.infrastructure.ai.messages.base import AIClient
from app.infrastructure.ai.messages.types import (
    ChatConfig,
    ChatResult,
    Message,
    ToolSpec,
)

logger = logging.getLogger(__name__)


def configured_fallback_models(primary: str, fallbacks: str | None = None) -> list[str]:
    """Primary model first, then distinct configured fallbacks."""
    models = [primary]
    raw = settings.AI_MODEL_FALLBACKS if fallbacks is None else fallbacks
    for name in raw.split(","):
        name = name.strip()
        if name and name not in models:
            models.append(name)
    return models


class FallbackAIClient:
    """AIClient that walks a model list on rate-limit errors only."""

    def __init__(self, inner: AIClient, models: list[str]) -> None:
        if not models:
            raise ValueError("at least one model is required")
        self._inner = inner
        self._models = models
        self.last_model: str = models[0]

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
        order = [config.model] + [m for m in self._models if m != config.model]
        result: ChatResult | None = None
        for model in order:
            self.last_model = model
            result = await self._inner.chat(
                messages,
                config=config.model_copy(update={"model": model}),
                system=system,
                tools=tools,
                response_model=response_model,
                expect_json=expect_json,
            )
            if result.ok or result.error is None or result.error.kind != "rate_limit":
                return result
            logger.warning("ai.fallback rate_limited model=%s; trying next", model)
        assert result is not None
        return result

    async def aclose(self) -> None:
        await self._inner.aclose()
