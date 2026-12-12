# 2026-12-12 — T08/T09 organization RAG manual validation

- Contributor: razvan
- Task: T08/T09 manual endpoint validation for organization-scoped embeddings, retrieval and citations.

## What changed and why

- Added this journal entry to record runtime acceptance coverage and blockers. No application source files were changed by this validation task.
- Created tenant A (`cd9eb07c-f344-4168-a632-6751c54e77b4`) with profile and brand guide fixture; tenant B (`30e426b0-0910-4670-88ca-d67ccf10300e`) under user `a453f68d-c33d-4c7d-99d1-de892c70d288`; and tenant C (`c543fcbc-0d19-435d-aa39-d0aabc8bd03d`) under user `939dd5e5-c9fd-4433-8901-187ef5fe29e4` for both-direction isolation checks.
- Created a clean synthetic tenant D (`b72e6a33-d5a8-4323-8e8c-4a80af577af1`) with brand `6284aaab-38c1-4a43-aa84-3498778ccac4`, Markdown guideline `49958fdc-84f2-4178-a87a-fa0752a18ee7`, and PDF guideline `1325a359-fc3f-4428-908a-6dbbcc08f15e`. Both assets reached `ready`.
- Applied migration branch `ab41d72c95e0`, then no-op merge `d81a9e3b4c62`; database is at the merged Alembic head.

## Files touched

- `journal/razvan/2026-12-12-organization-rag-validation.md`

## Architectural decisions raised to Razvan and resolution/status

- The implementation introduced a second Alembic head while product and market branches already existed. A no-op merge revision `d81a9e3b4c62` joined `ab41d72c95e0` and `c2d9dadfd7dd`; it was applied successfully. No downgrade was run.
- Local asset upload jobs initially could not reach staged files: `compose.yaml` declared the shared `asset-staging` volume for backend and worker, but the running worker container had no mounts. Read-only inspection showed the backend mounted `outreacher_asset-staging`, staged files remained there, and worker logs reported `FileNotFoundError` under `/var/lib/outreacher/asset-staging/`. Razvan authorized recreating only the worker with `docker compose up -d --force-recreate worker`; its runtime mount then included the shared volume. A fresh synthetic Markdown guideline `66ebe729-dbbe-4f0a-a431-78c583168f5c` transitioned pending → ready. The original failed assets were left untouched.
- Automatic approval review initially rejected a refresh because it would transmit organization content and questions to OpenAI. The user later explicitly authorized transmission of the synthetic fixtures/questions. A refresh against tenant A then returned 409 `knowledge_guide_not_ready` because its historical brand-guide asset had failed, so validation switched to clean tenant D.
- The authorized real refresh for tenant D reached OpenAI and returned 503 `embedding_provider_auth_failed` with the sanitized message that the provider rejected its configured credentials. A boolean-only in-container check confirmed the non-empty setting matches the known placeholder, matches the container environment and backend `.env`, and is unchanged by trimming. No credential value, prefix or length was recorded. No retry was made. Search, ask, citation quality, no-evidence behavior and stale-source updates remain unverified until a valid API key is configured locally.

## Checks

- Startup `git fetch origin` failed because `.git/FETCH_HEAD` is read-only. Initial worktree was clean on branch `razvan2` at `f8586ad`.
- Docker Compose API, Postgres, Redis, worker and scheduler were running. Provider key presence was checked as booleans only. Configured embedding model was `text-embedding-3-small` with 1536 dimensions; answer provider/model were OpenAI / `gpt-4.1-mini`.
- Live create API calls succeeded for tenant organizations, profiles, brands and guide assets. After worker recreation, new Markdown and PDF guide assets each transitioned pending → ready.
- All eight unauthorized calls between tenant A and tenant C returned 404: GET status, POST refresh, POST search and POST ask in both directions. Each was rejected before provider access.
- Status for clean tenant D was 200 with `missing`, revision 0. Its authorized real refresh returned 503 `embedding_provider_auth_failed`; no index was published and search/ask were not retried.
- Installed `poppler-utils` in the local backend container for a safe parser check. Direct local parser verification passed for synthetic Markdown (`ORG-LOCAL-MD-481`) and generated PDF (`ORG-LOCAL-PDF-926`, `750 milliliters`) using `_extract_guide`; no provider/network call was made in this parser check.
- No automated tests were added or run. Temporary no-reload Uvicorn processes on ports 8001–8005 were stopped after checks.

## Limitations and handoffs

- The configured OpenAI value is the placeholder `place-your-key-here`; configure a valid key locally, then rerun refresh/search/ask and freshness checks using clean tenant D and its ready Markdown/PDF guides.
- The worker staging-volume problem is resolved in the current local Compose runtime. Pre-recreation guide assets remain failed; they were not edited or deleted.
- Local test organizations and test account rows remain in the development database for follow-up.
