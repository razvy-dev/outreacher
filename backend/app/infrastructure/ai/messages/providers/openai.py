import asyncio
import json
from typing import Any

import openai
from openai import AsyncOpenAI

from app.infrastructure.ai.messages.base import BaseAIClient
from app.infrastructure.ai.messages.errors import (
    AIAuthError,
    AIError,
    AIInvalidJSONError,
    AIRateLimitError,
    AIResponseError,
    AITransportError,
)
from app.infrastructure.ai.messages.providers.common import parse_retry_after
from app.infrastructure.ai.messages.types import (
    ChatConfig,
    ChatResult,
    Message,
    StopReason,
    ToolCall,
    ToolSpec,
    Usage,
)

_STOP_REASONS: dict[str, StopReason] = {
    "stop": "end",
    "tool_calls": "tool_use",
    "function_call": "tool_use",
    "length": "max_tokens",
}


def to_openai_messages(system: str | None, messages: list[Message]) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": system}] if system else []
    for m in messages:
        if m.role == "tool":
            out.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": m.content})
        elif m.role == "assistant" and m.tool_calls:
            out.append({
                "role": "assistant",
                "content": m.content or None,
                "tool_calls": [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {
                            "name": c.name,
                            "arguments": json.dumps(c.arguments, ensure_ascii=False),
                        },
                    }
                    for c in m.tool_calls
                ],
            })
        else:
            out.append({"role": m.role, "content": m.content})
    return out


def to_openai_tools(tools: list[ToolSpec]) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
        }
        for t in tools
    ]


def _parse_arguments(raw: str | None) -> dict[str, Any]:
    if raw is None or not raw.strip():
        return {}
    try:
        value = json.loads(raw)
    except ValueError:
        raise AIInvalidJSONError("Tool call arguments were not valid JSON.") from None
    if not isinstance(value, dict):
        raise AIInvalidJSONError("Tool call arguments must be a JSON object.")
    return value


def from_openai_response(response: Any) -> ChatResult:
    try:
        choice = response.choices[0]
        message = choice.message
        tool_calls = [
            ToolCall(
                id=call.id,
                name=call.function.name,
                arguments=_parse_arguments(call.function.arguments),
            )
            for call in (message.tool_calls or [])
            if getattr(call, "type", "function") == "function"
        ]
        usage = Usage(
            input_tokens=getattr(response.usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(response.usage, "completion_tokens", 0) or 0,
        )
        return ChatResult(
            text=message.content or "",
            tool_calls=tool_calls,
            stop_reason=_STOP_REASONS.get(choice.finish_reason),
            usage=usage,
            raw=response,
        )
    except AIError:
        raise
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        raise AIResponseError("Unexpected OpenAI response shape") from exc


def map_error(exc: Exception) -> AIError | None:
    """Translate an OpenAI SDK exception; None if it is not one. Never uses str(exc)."""
    if isinstance(exc, openai.APIConnectionError):
        return AITransportError("OpenAI connection failed or timed out")
    if isinstance(exc, openai.APIStatusError):
        status = exc.status_code
        if status == 429:
            if getattr(exc, "code", None) == "insufficient_quota":
                return AIResponseError("OpenAI quota exceeded (429)")
            return AIRateLimitError(
                "OpenAI rate limit (429)", retry_after_s=parse_retry_after(exc.response)
            )
        if status in (401, 403):
            return AIAuthError(f"OpenAI authentication failed ({status})")
        if status in (408, 409) or status >= 500:
            return AITransportError(f"OpenAI service error ({status})")
        return AIResponseError(f"OpenAI request rejected ({status})")
    if isinstance(exc, openai.APIResponseValidationError):
        return AIResponseError("Unexpected OpenAI response shape")
    return None


class OpenAIClient(BaseAIClient):
    def __init__(self, sdk: AsyncOpenAI, *, sleep=asyncio.sleep):
        super().__init__(sleep=sleep)
        self._sdk = sdk

    async def _complete(
        self,
        system: str | None,
        messages: list[Message],
        tools: list[ToolSpec] | None,
        config: ChatConfig,
    ) -> ChatResult:
        kwargs: dict[str, Any] = {
            "model": config.model,
            "max_completion_tokens": config.max_tokens,
            "messages": to_openai_messages(system, messages),
        }
        if tools:
            kwargs["tools"] = to_openai_tools(tools)
        if config.temperature is not None:
            kwargs["temperature"] = config.temperature

        try:
            response = await self._sdk.chat.completions.create(**kwargs)
        except Exception as exc:
            mapped = map_error(exc)
            if mapped is None:
                raise
            raise mapped from exc
        return from_openai_response(response)
