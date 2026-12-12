# Market taxonomy read API

- **Contributor**: `razvan`
- **Task**: T18 supporting taxonomy lookup; expose seeded market taxonomies for visualization and selection.
- Added public paginated `GET /markets/` and substring `GET /markets/search` endpoints. Both return `data` and total `count`, support `skip`/`limit`, and optionally filter by `iab_content` or `iab_audience`.
- **Files touched**: `backend/app/modules/market/{schemas.py,repository.py,service.py,router.py}`, `backend/app/api/router.py`, and generated frontend API client files.
- **Architectural decisions**: Read endpoints share the existing `market` table and retain taxonomy/version identifiers in responses. The market-country and market-industry association tables and migration were already added and applied in the preceding T18 foundation change.
- **Checks**: Ruff check/format and `git diff --check` passed. Live requests returned 2 paginated IAB content rows (704 total) and 5 `education` search matches (13 total). Frontend OpenAPI client generation succeeded from the Compose-network backend.
- **Limitations and handoff**: Organization profile persistence and profile-market associations fall under Sebi’s T06 ownership in `docs/spec/sebi/sebi-tasks.md`; no profile work was changed pending task-owner clarification. Startup `git fetch origin` could not update `.git/FETCH_HEAD` because Git metadata is read-only.
