import asyncio
import json
import logging
import math
import uuid
from typing import Any

import httpx
import httpx2
from google.genai import Client, errors, types

from app.infrastructure.ai.messages.base import BaseAIClient
from app.infrastructure.ai.messages.errors import (
    AIAuthError,
    AIError,
    AIRateLimitError,
    AIResponseError,
    AITransportError,
)
from app.infrastructure.ai.messages.providers.common import parse_retry_after
from app.infrastructure.ai.messages.types import ChatConfig, ChatResult, Message, ToolCall, ToolSpec, Usage

logger = logging.getLogger(__name__)

EMPTY_TEXT = "(empty)"
UNKNOWN_TOOL = "unknown_tool"
_TRANSPORT_ERRORS = (httpx.TransportError, httpx2.TransportError)


def _tool_response(content: str) -> dict[str, Any]:
    try:
        value = json.loads(content)
    except ValueError:
        return {"result": content}
    return value if isinstance(value, dict) else {"result": content}


def to_gemini_contents(messages: list[Message]) -> list[types.Content]:
    """Gemini has no tool-call ids: results are matched by function name, so ids are not sent."""
    out: list[types.Content] = []
    names: dict[str, str] = {}
    for m in messages:
        if m.role == "tool":
            name = m.name or names.get(m.tool_call_id or "") or UNKNOWN_TOOL
            part = types.Part(
                function_response=types.FunctionResponse(
                    name=name, response=_tool_response(m.content)
                )
            )
            last = out[-1] if out else None
            if last and last.role == "user" and all(p.function_response for p in last.parts):
                last.parts.append(part)
            else:
                out.append(types.Content(role="user", parts=[part]))
        elif m.role == "user":
            out.append(types.Content(role="user", parts=[types.Part(text=m.content or EMPTY_TEXT)]))
        else:
            parts = [types.Part(text=m.content)] if m.content else []
            for c in m.tool_calls:
                names[c.id] = c.name
                parts.append(
                    types.Part(function_call=types.FunctionCall(name=c.name, args=c.arguments))
                )
            out.append(
                types.Content(role="model", parts=parts or [types.Part(text=EMPTY_TEXT)])
            )
    return out


def to_gemini_tools(tools: list[ToolSpec]) -> list[types.Tool]:
    return [
        types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name=t.name, description=t.description, parameters_json_schema=t.parameters
                )
                for t in tools
            ]
        )
    ]


def _new_call_id() -> str:
    return f"call_{uuid.uuid4().hex[:24]}"


def from_gemini_response(response: Any) -> ChatResult:
    try:
        candidates = response.candidates
        if not candidates:
            raise AIResponseError("Gemini returned no candidates (blocked or empty)")
        candidate = candidates[0]
        texts: list[str] = []
        tool_calls: list[ToolCall] = []
        content = candidate.content
        for part in (content.parts or []) if content else []:
            if part.function_call is not None:
                call = part.function_call
                tool_calls.append(
                    ToolCall(
                        id=call.id or _new_call_id(),
                        name=call.name,
                        arguments=dict(call.args or {}),
                    )
                )
            elif part.text and not part.thought:
                texts.append(part.text)

        finish = getattr(candidate.finish_reason, "name", None)
        if tool_calls:
            stop_reason = "tool_use"
        elif finish == "STOP":
            stop_reason = "end"
        elif finish == "MAX_TOKENS":
            stop_reason = "max_tokens"
        else:
            stop_reason = None

        meta = response.usage_metadata
        usage = Usage(
            input_tokens=(meta.prompt_token_count or 0) if meta else 0,
            output_tokens=((meta.candidates_token_count or 0) + (meta.thoughts_token_count or 0))
            if meta
            else 0,
        )
        return ChatResult(
            text="".join(texts),
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            usage=usage,
            raw=response,
        )
    except AIError:
        raise
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        raise AIResponseError("Unexpected Gemini response shape") from exc


def _retry_delay(exc: errors.APIError) -> float | None:
    header = parse_retry_after(exc.response)
    if header is not None:
        return header
    try:
        for detail in exc.details["error"]["details"]:
            if str(detail.get("@type", "")).endswith("RetryInfo"):
                value = float(str(detail["retryDelay"]).rstrip("s"))
                return value if math.isfinite(value) and value >= 0 else None
    except (AttributeError, KeyError, TypeError, ValueError):
        pass
    return None


def map_error(exc: Exception) -> AIError | None:
    """Translate a Gemini SDK or transport exception; None if it is neither. Never uses str(exc)."""
    if isinstance(exc, _TRANSPORT_ERRORS):
        return AITransportError("Gemini connection failed or timed out")
    if isinstance(exc, errors.APIError):
        code = exc.code
        if code == 429:
            return AIRateLimitError("Gemini rate limit (429)", retry_after_s=_retry_delay(exc))
        if code in (401, 403) or (code == 400 and "api key" in str(exc.message or "").lower()):
            return AIAuthError(f"Gemini authentication failed ({code})")
        if code in (408, 409) or code >= 500:
            return AITransportError(f"Gemini service error ({code})")
        return AIResponseError(f"Gemini request rejected ({code})")
    return None


class GeminiClient(BaseAIClient):
    def __init__(self, sdk: Client, *, sleep=asyncio.sleep):
        super().__init__(sleep=sleep)
        self._sdk = sdk

    async def _complete(
        self,
        system: str | None,
        messages: list[Message],
        tools: list[ToolSpec] | None,
        config: ChatConfig,
    ) -> ChatResult:
        gen_config = types.GenerateContentConfig(
            max_output_tokens=config.max_tokens,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        if system:
            gen_config.system_instruction = system
        if tools:
            gen_config.tools = to_gemini_tools(tools)
        if config.temperature is not None:
            gen_config.temperature = config.temperature

        try:
            response = await self._sdk.aio.models.generate_content(
                model=config.model,
                contents=to_gemini_contents(messages),
                config=gen_config,
            )
        except Exception as exc:
            mapped = map_error(exc)
            if mapped is None:
                raise
            raise mapped from exc
        return from_gemini_response(response)

    async def aclose(self) -> None:
        try:
            await self._sdk.aio.aclose()
        except Exception:
            logger.warning("ai client close failed", exc_info=False)
