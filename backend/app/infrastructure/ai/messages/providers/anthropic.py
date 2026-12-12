import asyncio
from typing import Any

import anthropic
from anthropic import AsyncAnthropic

from app.infrastructure.ai.messages.base import BaseAIClient
from app.infrastructure.ai.messages.errors import (
    AIAuthError,
    AIError,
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

EMPTY_TEXT = "(empty)"
MAX_TEMPERATURE = 1.0

_STOP_REASONS: dict[str, StopReason] = {
    "end_turn": "end",
    "tool_use": "tool_use",
    "max_tokens": "max_tokens",
    "stop_sequence": "stop_sequence",
}


def _text_block(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text or EMPTY_TEXT}


def _append_user_blocks(out: list[dict], blocks: list[dict]) -> None:
    """Merge into the previous user message; Anthropic needs all tool results in one."""
    if out and out[-1]["role"] == "user":
        content = out[-1]["content"]
        for block in blocks:
            if block["type"] == "tool_result":
                at = next((i for i, b in enumerate(content) if b["type"] != "tool_result"), len(content))
                content.insert(at, block)
            else:
                content.append(block)
    else:
        out.append({"role": "user", "content": list(blocks)})


def to_anthropic_messages(messages: list[Message]) -> list[dict]:
    out: list[dict] = []
    for m in messages:
        if m.role == "tool":
            block = {
                "type": "tool_result",
                "tool_use_id": m.tool_call_id,
                "content": m.content or EMPTY_TEXT,
            }
            _append_user_blocks(out, [block])
        elif m.role == "user":
            _append_user_blocks(out, [_text_block(m.content)])
        elif m.tool_calls:
            blocks: list[dict] = [_text_block(m.content)] if m.content else []
            blocks += [
                {"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments}
                for c in m.tool_calls
            ]
            out.append({"role": "assistant", "content": blocks})
        else:
            out.append({"role": "assistant", "content": m.content or EMPTY_TEXT})
    return out


def to_anthropic_tools(tools: list[ToolSpec]) -> list[dict]:
    return [
        {"name": t.name, "description": t.description, "input_schema": t.parameters}
        for t in tools
    ]


def from_anthropic_response(response: Any) -> ChatResult:
    try:
        texts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in response.content:
            if block.type == "text":
                texts.append(block.text)
            elif block.type == "tool_use":
                tool_calls.append(
                    ToolCall(id=block.id, name=block.name, arguments=dict(block.input or {}))
                )
        usage = Usage(
            input_tokens=response.usage.input_tokens or 0,
            output_tokens=response.usage.output_tokens or 0,
        )
        return ChatResult(
            text="".join(texts),
            tool_calls=tool_calls,
            stop_reason=_STOP_REASONS.get(response.stop_reason),
            usage=usage,
            raw=response,
        )
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise AIResponseError("Unexpected Anthropic response shape") from exc


def map_error(exc: Exception) -> AIError | None:
    """Translate an Anthropic SDK exception; None if it is not one. Never uses str(exc)."""
    if isinstance(exc, anthropic.APIConnectionError):
        return AITransportError("Anthropic connection failed or timed out")
    if isinstance(exc, anthropic.APIStatusError):
        status = exc.status_code
        if status == 429:
            return AIRateLimitError("Anthropic rate limit (429)", retry_after_s=parse_retry_after(exc.response))
        if status in (401, 403):
            return AIAuthError(f"Anthropic authentication failed ({status})")
        if status in (408, 409) or status >= 500:
            return AITransportError(f"Anthropic service error ({status})")
        return AIResponseError(f"Anthropic request rejected ({status})")
    if isinstance(exc, anthropic.APIResponseValidationError):
        return AIResponseError("Unexpected Anthropic response shape")
    return None


class AnthropicClient(BaseAIClient):
    def __init__(self, sdk: AsyncAnthropic, *, sleep=asyncio.sleep):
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
            "max_tokens": config.max_tokens,
            "messages": to_anthropic_messages(messages),
        }
        if system:
            kwargs["system"] = system
        if tools:
            kwargs["tools"] = to_anthropic_tools(tools)
        if config.temperature is not None:
            kwargs["temperature"] = min(config.temperature, MAX_TEMPERATURE)

        try:
            response = await self._sdk.messages.create(**kwargs)
        except Exception as exc:
            mapped = map_error(exc)
            if mapped is None:
                raise
            raise mapped from exc
        return from_anthropic_response(response)
