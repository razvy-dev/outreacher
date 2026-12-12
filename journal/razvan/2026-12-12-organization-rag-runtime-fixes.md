# 2026-12-12 — Organization RAG runtime fixes

- **Contributor:** razvan
- **Task:** T08/T09 follow-up runtime validation and bug fixing

## What changed and why

- Increased the organization-knowledge answer budget from 1200 to 4096 max output tokens. Razvan explicitly allowed increasing tokens after Gemini thinking tokens consumed the prior budget and caused truncated JSON.
- Made the grounded-answer system prompt require only a JSON object shaped as `{"answer": string, "citation_ids": string[]}`. The previous prompt expected structured output without explicitly requiring JSON, which made provider responses less reliable.
- Rebuilt and recreated the local backend image/container. The Dockerfile already declared `poppler-utils`, but the previously running image lacked `pdftotext`; the rebuilt container now has it.

## Files touched

- `backend/app/modules/organization_knowledge/service.py`
- `journal/razvan/2026-12-12-organization-rag-runtime-fixes.md`

## Architectural decisions raised to Razvan and resolution/status

- Answer output budget increased to 4096 tokens for this endpoint. **Status:** authorized by Razvan in the bug-fix request.
- No new embedding provider or fallback was added. OpenAI remains the production embedding provider, consistent with the existing T05/T08/T09 boundary.

## Checks

- Recreated the backend so Compose loaded the updated provider configuration. Boolean-only checks confirmed the configured OpenAI value is present and no longer equals the documented placeholder; no secret value was printed.
- Real refresh before rebuild returned `knowledge_pdf_parser_unavailable`; after rebuilding, `pdftotext` is present in the backend container.
- Real OpenAI embedding validation still returns provider `401 AuthenticationError` for the configured key, including after checking for surrounding whitespace. The key also does not duplicate the configured Gemini or Anthropic values. This is a credential/configuration blocker, not validated as an application defect.
- Validated the fixed answer path using real Gemini embeddings and the repository's real Gemini chat adapter against synthetic tenant D. Refresh reached `ready`, revision 6, with 5 sources and 5 passages. Five questions produced correct grounded answers and citations:
  - capacity/warranty: 620 milliliters and eight years, citing PDF page 1 and profile;
  - brand voice/style: practical, calm, friendly and simple outdoor product photography, citing brand;
  - health/purification claims: not allowed, citing PDF page 1 and profile;
  - internal profile marker: `D-PROFILE-GREEN-204`, citing profile;
  - price: explicitly reported missing evidence with no citations.
- `ruff check`, `ruff format --check`, `mypy`, and `ty check` passed for `app/modules/organization_knowledge` and `app/infrastructure/ai/embeddings`.
- No automated tests were added, per repository instructions.

## Limitations and handoffs

- Production OpenAI-backed refresh/search/ask remains unverified until a valid OpenAI credential is configured. The current configured value is rejected by OpenAI with 401.
- The synthetic tenant D index currently contains Gemini-harness validation vectors; a successful production refresh with OpenAI is still required once credentials are corrected.
- Other concurrent uncommitted files exist in the worktree and were not part of this fix.
