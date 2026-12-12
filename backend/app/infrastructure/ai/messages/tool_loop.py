import asyncio
import logging

from pydantic import BaseModel

from app.infrastructure.ai.messages.base import AIClient
from app.infrastructure.ai.messages.toolset import Toolset
from app.infrastructure.ai.messages.types import ChatConfig, ChatError, ChatResult, Message, ToolCall, Usage

logger = logging.getLogger(__name__)

class ToolRun(BaseModel):
    result: ChatResult
    steps: int

async def run_with_tools(
        client: AIClient,
        messages: list[Message],
        *,
        config: ChatConfig,
        system: str | None,
        toolset: Toolset,
        response_model: type[BaseModel] | None = None,
        max_steps: int = 6,
        token_budget: int = 50_000,
        tool_timeout_s: float = 15.0,
) -> ToolRun:
    """loop to chat with the model and run his tool"""

    specs = toolset.specs()
    known = {spec.name for spec in specs}
    history = list(messages)
    total = Usage()

    for step in range(1, max_steps + 1):
        result = await client.chat(
            history, config=config, system=system, tools=specs, response_model=response_model
        )
        total = total + result.usage
        result = result.model_copy(update={"usage": total})

        if not result.ok or not result.tool_calls:
            return ToolRun(result=result, steps=step)

        if step == max_steps:
            return _gave_up("max_steps reached", total, step)
        if total.input_tokens + total.output_tokens > token_budget:
            return _gave_up("token budget spent", total, step)

        history.append(Message(role="assistant", content=result.text, tool_calls=result.tool_calls))
        for tool_call in result.tool_calls:
            text = await _run_tool(toolset, known, tool_call, tool_timeout_s)
            history.append(
                Message(role="tool", name=tool_call.name, tool_call_id=tool_call.id, content=text)
            )

    raise AssertionError("unreachable: the last step always returns")

async def _run_tool(toolset: Toolset, known: set[str], call: ToolCall, timeout_s: float) -> str:
    """Never raises: whatever goes wrong comes back as text the model can read."""
    if call.name not in known:
        return f"error: unknown tool {call.name}"
    try:
        async with asyncio.timeout(timeout_s):
            return await toolset.call(call.name, call.arguments)
    except TimeoutError:
        return f"error: {call.name} timed out"
    except Exception:
        # name only: arguments and results can hold patient data, and so can the exception text
        logger.warning("tool failed name=%s", call.name)
        return f"error: {call.name} failed"

def _gave_up(reason: str, usage: Usage, steps: int) -> ToolRun:
    error = ChatError(kind="bad_response", message=reason, retryable=False)
    return ToolRun(result=ChatResult(stop_reason="error", usage=usage, error=error), steps=steps)
