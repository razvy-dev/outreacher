# Organization knowledge tool for campaign generation

- Contributor: razvan
- Task: User-directed campaign generation integration; no technical task ID assigned.

## What changed
- Campaign and per-Short localization now run through the existing bounded AI tool loop and discover the organization's read-only knowledge MCP tools.
- Each run mints a short-lived `knowledge:read` token scoped to the campaign organization's owner and organization, then connects to the configured MCP server (default `http://backend:8000/mcp/`).
- Prompts direct the model to retrieve applicable brand voice, audience guidance and approved product facts, respect retrieved constraints, and cite passage IDs in the rationale when used.
- Existing structured output schemas and limits remain in place; tool execution is bounded to four model steps, 20,000 tokens and 30 seconds per tool call.

## Files touched
- `backend/app/infrastructure/tasks/campaign_internationalization.py`
- `journal/razvan/2026-12-12-campaign-generation-knowledge-tool.md`

## Architectural decisions
- Reused the existing authenticated MCP read tools rather than creating a second retrieval interface. The worker acts as the organization owner and receives only the existing `knowledge:read` scope; MCP still resolves and validates the active owner/organization.
- Existing tool discovery exposes both `organization_knowledge_status` and `organization_knowledge_search`; no write or approval tools are available to generation.

## Checks
- Python `compileall` for the modified task passed.
- `git diff --check` passed.
- Ruff/mypy and live tool-call verification could not run: system Python lacks project dependencies; `uv` first could not write its home cache, then refused to repair the repo's broken `.venv` because `.venv/CACHEDIR.TAG` is read-only. A working MCP endpoint, AI provider key, database, and ready organization index are also required for live retrieval.
- Startup `git fetch origin` was attempted as required but could not update `.git/FETCH_HEAD` because Git metadata is read-only.

## Limitations and follow-up
- No automated tests were added, per repository instructions.
- Live end-to-end generation should be run after restoring the backend virtualenv and configuring an active DB, MCP service, AI provider, and ready organization knowledge index.
