# 2026-12-12 — Organization Knowledge Chat Interface via Messages API + Streamable HTTP MCP

- **Contributor**: `alex`
- **Task**: Organization RAG Chat interface powered by `app/infrastructure/ai/messages` (`run_with_tools` + `McpToolset`), a Streamable HTTP MCP server exposing Razvan's `organization_knowledge` RAG tools, PostgreSQL conversation persistence, and `/dashboard/chat`.
- **Related spec task IDs**: T02 (Streamable HTTP MCP adapter & scoped authentication), T03 contribution (bounded `run_with_tools` agent execution), M11 (`organization_knowledge` consumption).

## What changed and why

### 1. Streamable HTTP MCP Server & Scoped Bearer Authentication (`backend/app/infrastructure/mcp/`)
- Added `auth.py`:
  - `create_mcp_access_token(user_id, organization_id, scopes=["knowledge:read"], expires_delta=5m)` minting short-lived HS256 JWTs scoped to `aud="outreacher-mcp"` and `org_id`.
  - `OutreacherMcpTokenVerifier` verifying Bearer tokens (both scoped MCP tokens and standard Outreacher user session JWTs for external MCP clients) against active PostgreSQL `User` and `Organization` records (`DeletionState.ACTIVE`), returning MCP `AccessToken` principals with verified `user_id` and `organization_id` claims.
- Added `server.py`:
  - `build_mcp_server()` exposing two read-only MCP tools (`organization_knowledge_status` and `organization_knowledge_search`) backed by `OrganizationKnowledgeService` with strict tenant isolation and zero human-approval/mutation tools exposed.
  - `build_mcp_http_app()` configuring `TransportSecuritySettings` (`MCP_ALLOWED_HOSTS` + `FRONTEND_HOST`) and mounting Streamable HTTP at `/mcp` on `app.main:app` with FastAPI `lifespan` managing `mcp_http_app`'s `StreamableHTTPSessionManager`.
- Added `MCP_SERVER_URL` and `MCP_ALLOWED_HOSTS` settings in `backend/app/core/config.py`.

### 2. PostgreSQL Chat Persistence & Alembic Migration (`backend/app/modules/chat/`)
- Added `enums.py` (`ChatMessageRole`: `user`, `assistant`) and `models.py`:
  - `ChatThread` (`chat_thread`): `id`, `organization_id` (`ON DELETE CASCADE`), `user_id` (`ON DELETE CASCADE`), `title`, `created_at`, `updated_at`.
  - `ChatMessage` (`chat_message`): `id`, `thread_id` (`ON DELETE CASCADE`), `organization_id` (`ON DELETE CASCADE`), `role`, `content`, `citations` (JSON), `tool_calls_count`, `provider`, `model`, `input_tokens`, `output_tokens`, `created_at`.
- Registered `ChatMessageRole`, `ChatThread`, and `ChatMessage` in `backend/app/alembic/env.py` and added migration `backend/app/alembic/versions/f3b8c9d2e4a1_add_chat_thread_and_message_tables.py` (`down_revision = "a9467d78a799"`).

### 3. Chat Service (`McpToolset` + `run_with_tools`) & REST API (`backend/app/modules/chat/`)
- Added `schemas.py`, `repository.py`, `service.py`, and `router.py` (`/api/v1/chat`, tag `["chat"]`), registered in `backend/app/api/router.py`:
  - `GET /api/v1/chat/threads` — organization-scoped thread list with batch-computed `message_count` and `last_message_preview`.
  - `POST /api/v1/chat/threads` — create conversation thread.
  - `GET /api/v1/chat/threads/{thread_id}` — thread metadata and ordered message history.
  - `PATCH /api/v1/chat/threads/{thread_id}` — rename thread.
  - `DELETE /api/v1/chat/threads/{thread_id}` — delete thread and cascade messages.
  - `POST /api/v1/chat/threads/{thread_id}/messages` — executes a multi-turn `run_with_tools` loop using `build_client(settings.AI_PROVIDER, ...)` and `McpToolset` over Streamable HTTP (`/mcp/`), optionally auto-refreshing missing/stale knowledge indexes (`auto_refresh_knowledge=True`), validating returned `citation_ids` against both MCP-captured passages and current PostgreSQL `OrganizationKnowledgePassage` rows after async awaits, auto-titling new threads from the first user prompt, and persisting the turn atomically.
- Added HTTP `429` to `ERROR_RESPONSES` in `backend/app/main.py` and regenerated `frontend/src/lib/api/generated/*` via `@hey-api/openapi-ts`.

### 4. Frontend `/dashboard/chat` Experience (`frontend/src/`)
- Added `frontend/src/hooks/use-chat.ts` wrapping generated TanStack Query hooks for chat threads, messages, and organization knowledge status/refresh.
- Built modular chat UI under `frontend/src/components/chat/`:
  - `knowledge-status-card.tsx` — live RAG index status pill, tabular `Sources` / `Passages` / `Revision` metrics, `"Auto-sync before asking"` toggle, manual `"Sync index now"` trigger, and inline error feedback.
  - `chat-thread-list.tsx` — saved conversation rail with `"New chat"`, active selection, previews, timestamps, and delete controls.
  - `chat-message-list.tsx` — starter prompt cards for brand voice, products/EUR tiers, ICPs, and markets; optimistic pending turn with MCP progress indicator; assistant replies with MCP tool-call badge, model tag, and expandable grounded citation drawer (`source_kind`, `source_title`, `locator`, similarity `%`, and excerpt).
  - `chat-composer.tsx` — React Hook Form + Zod message composer (`Enter` to send, `Shift+Enter` for newline, draft preservation on error).
  - `chat-workspace.tsx` — desktop two-column layout, mobile collapsible sidebar toggle, and React Hook Form inline thread rename.
- Added `frontend/src/app/(protected)/dashboard/chat/page.tsx` and linked `"Organization RAG chat"` from `frontend/src/app/(protected)/dashboard/page.tsx`.

## Files touched

### Backend
- `backend/app/core/config.py`
- `backend/app/main.py`
- `backend/app/api/router.py`
- `backend/app/alembic/env.py`
- `backend/app/alembic/versions/f3b8c9d2e4a1_add_chat_thread_and_message_tables.py` (new)
- `backend/app/infrastructure/mcp/__init__.py` (new)
- `backend/app/infrastructure/mcp/auth.py` (new)
- `backend/app/infrastructure/mcp/server.py` (new)
- `backend/app/modules/chat/__init__.py` (new)
- `backend/app/modules/chat/enums.py` (new)
- `backend/app/modules/chat/models.py` (new)
- `backend/app/modules/chat/schemas.py` (new)
- `backend/app/modules/chat/repository.py` (new)
- `backend/app/modules/chat/service.py` (new)
- `backend/app/modules/chat/router.py` (new)

### Frontend
- `frontend/src/lib/api/generated/*` (regenerated via `npm run api:generate`)
- `frontend/src/hooks/use-chat.ts` (new)
- `frontend/src/components/chat/knowledge-status-card.tsx` (new)
- `frontend/src/components/chat/chat-thread-list.tsx` (new)
- `frontend/src/components/chat/chat-message-list.tsx` (new)
- `frontend/src/components/chat/chat-composer.tsx` (new)
- `frontend/src/components/chat/chat-workspace.tsx` (new)
- `frontend/src/app/(protected)/dashboard/chat/page.tsx` (new)
- `frontend/src/app/(protected)/dashboard/page.tsx`

## Architectural decisions raised to Razvan and resolution

1. **Branch integration (`origin/razvan2`)**: User merged `origin/razvan2` manually prior to implementation; conflicts and `Product.venue_address` alignment were resolved in `alex-dev2`.
2. **Tool connection architecture**: Confirmed **Streamable HTTP MCP server (`/mcp`) + `McpToolset` via `run_with_tools`**. Scoped short-lived JWTs (`aud="outreacher-mcp"`, `scopes=["knowledge:read"]`) authenticate internal `McpToolset` calls; `OutreacherMcpTokenVerifier` enforces active user + active organization ownership and excludes all human-approval commands.
3. **Chat persistence**: Confirmed **PostgreSQL persistence** (`chat_thread` + `chat_message` tables with `organization_id` FKs and `ON DELETE CASCADE`, migration `f3b8c9d2e4a1`).
4. **UI placement & index lifecycle**: Confirmed **dedicated `/dashboard/chat` route** with both manual `"Sync index now"` and optional `"Auto-sync before asking"` (`auto_refresh_knowledge=True`).

## Checks & Playwright verification

- **Backend static checks**:
  - `uv run mypy app/infrastructure/mcp app/modules/chat app/main.py app/api/router.py app/core/config.py` — **passed** (0 issues across 13 files; note pre-existing untyped warnings exist in untouched `app/infrastructure/ai/messages/`).
  - `uv run ty check ...` on the same 13 files — **passed**.
  - `uv run ruff check ...` and `uv run ruff format --check ...` — **passed**.
- **Database & live MCP verification (Docker Compose)**:
  - `docker compose exec backend uv sync --locked` & `uv run alembic upgrade head` — **passed** (`f3b8c9d2e4a1 (head)` applied cleanly on PostgreSQL 18).
  - Verified live TCP `McpToolset("http://127.0.0.1:8000/mcp/", ...)`: invalid JWT rejected at HTTP auth boundary; valid scoped JWT discovered `['organization_knowledge_status', 'organization_knowledge_search']` and executed `organization_knowledge_status` over Streamable HTTP; PostgreSQL `ChatService` CRUD lifecycle verified and cleaned up.
- **Frontend checks & Playwright CLI flow**:
  - `OPENAPI_INPUT=/tmp/outreacher_openapi.json npm run api:generate` — **passed**.
  - `npx tsc --noEmit` — **passed** (0 errors).
  - `npm run lint` (`eslint`) — **passed** (0 errors/warnings).
  - Exercised live browser flow via `.agents/skills/playwright/scripts/playwright_cli.sh` on `http://localhost:3000/dashboard` -> `/dashboard/chat` at desktop (`1280x800`) and mobile (`390x844`): verified navigation link, thread creation, inline React Hook Form thread rename (`"Brand Voice Check"`), manual knowledge sync structured error banner (`409` pending guideline upload), thread deletion cleanup, and responsive sidebar toggle.
- `git diff --check` — **passed**.

## Known limitations, follow-ups, and handoffs

- **Live embedding & OpenAI chat turn**: In the local `backend/.env`, `OPENAI_API_KEY` is still set to the placeholder value (needed by `OrganizationKnowledgeService` for `text-embedding-3-small` embeddings and when `AI_PROVIDER=openai`), and the dev test organization currently has an unfinished guideline upload (`409` on refresh). Once a valid `OPENAI_API_KEY` is configured (and any non-ready guideline upload finishes or is removed), full embedding refresh and grounded `organization_knowledge_search` chat replies work without code changes.
- **Sidebar integration handoff for Sebi**: When `origin/sebi-new` (`DashboardShell` + `Sidebar`) is merged, add a `"Chat"` (`MessageSquareText`) `NavLink` pointing to `/dashboard/chat` in `frontend/src/components/dashboard/sidebar.tsx`.
- **T10 deletion handoff for Razvan**: `chat_thread` and `chat_message` include `ON DELETE CASCADE` foreign keys on `organization.id`; include them alongside `organization_knowledge_*` in T10 tenant-deletion verification.
