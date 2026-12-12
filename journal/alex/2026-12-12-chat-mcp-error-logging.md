# 2026-12-12 — Chat MCP failure diagnostics (Alex)

- Contributor: alex. Task: debug the "Could not connect to the organization knowledge MCP server" error on Railway (follow-up to the organization RAG chat work).
- Changed: `backend/app/modules/chat/service.py` now calls `logger.exception(...)` with the MCP URL before raising `mcp_connection_failed`. The generic catch previously hid the real cause.
- Architectural decisions: none.
- Checks: none run. Logging-only change.
- Observations: On Railway, `_resolve_mcp_url` falls back to port 8000 when `request.url.port` is empty behind the proxy, while the service listens on `$PORT` (8080). Setting `MCP_SERVER_URL=http://127.0.0.1:8080/mcp/` should be tried. Local Docker logs also showed OpenAI 401, so `OPENAI_API_KEY` must be valid.
- Follow-up: once the traceback is available, decide whether `_resolve_mcp_url` should read `PORT` from the environment.

## Update
- Railway traceback showed `httpx2.ConnectError: All connection attempts failed` to the self-MCP URL. `backend/app/modules/chat/router.py::_resolve_mcp_url` now uses `$PORT` when set (then `request.url.port`, then 8000). `MCP_SERVER_URL`, when set, still takes priority, so remove or correct it on Railway.
- Not verified locally. Locally `PORT` is unset, so behaviour is unchanged.
