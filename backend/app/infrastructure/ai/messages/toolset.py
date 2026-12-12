from contextlib import AsyncExitStack
from typing import Any, Protocol

from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client
from mcp.shared.exceptions import MCPError
from mcp_types import TextContent

from app.infrastructure.ai.messages.types import ToolSpec


class Toolset(Protocol):
    """what a loop needs from a toolset: a description and how to run them"""

    def specs(self) -> list[ToolSpec]: ...

    async def call(self, name: str, arguments: dict[str, Any]) -> str: ...

def tool_spec(name: str, description: str, parameters: dict[str, Any] | None = None) -> ToolSpec:
    """tools can take no params, respect that"""

    return ToolSpec(
        name=name,
        description=description,
        parameters=parameters or {"type": "object", "properties": {}}
    )

class FakeToolset:
    """For tests: fixed answers per tool; an Exception value is raised when the tool is called."""

    def __init__(self, specs: list[ToolSpec], results: dict[str, str | Exception]):
        self._specs = specs
        self._results = results
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def specs(self) -> list[ToolSpec]:
        return self._specs

    async def call(self, name: str, arguments: dict[str, Any]) -> str:
        self.calls.append((name, arguments))
        result = self._results[name]
        if isinstance(result, Exception):
            raise result
        return result


class McpToolset:
    """The tools of one MCP endpoint, reached with the call's token. Use as `async with`."""

    def __init__(self, url: str, token: str, *, server: Any = None):
        self._url = url
        self._token = token
        self._server = server  # tests only: anything Client accepts instead of the URL
        self._stack: AsyncExitStack | None = None
        self._client: Client | None = None
        self._specs: list[ToolSpec] = []

    async def __aenter__(self) -> "McpToolset":
        stack = AsyncExitStack()
        try:
            if self._server is not None:
                target = self._server
            else:
                http = await stack.enter_async_context(
                    create_mcp_http_client(headers={"Authorization": f"Bearer {self._token}"})
                )
                target = streamable_http_client(self._url, http_client=http)
            self._client = await stack.enter_async_context(Client(target))
            listing = await self._client.list_tools()
            self._specs = [
                ToolSpec(name=t.name, description=t.description or "", parameters=t.input_schema)
                for t in listing.tools
            ]
        except BaseException:
            await stack.aclose()
            raise
        self._stack = stack
        return self

    async def __aexit__(self, *exc_info: Any) -> None:
        if self._stack is not None:
            await self._stack.aclose()
        self._stack = self._client = None

    def specs(self) -> list[ToolSpec]:
        if self._client is None:
            raise RuntimeError("McpToolset must be used inside `async with`")
        return self._specs

    async def call(self, name: str, arguments: dict[str, Any]) -> str:
        if self._client is None:
            raise RuntimeError("McpToolset must be used inside `async with`")
        try:
            result = await self._client.call_tool(name, arguments)
        except MCPError as exc:
            # a server that refuses at protocol level (an unknown tool) is text for the model too
            return f"error: {exc.message}"
        text = "\n".join(b.text for b in result.content if isinstance(b, TextContent))
        if result.is_error:
            return f"error: {text or name + ' failed'}"
        return text
