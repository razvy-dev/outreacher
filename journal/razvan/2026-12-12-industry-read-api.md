# Industry read API

- Contributor: razvan
- Task: Expose industry search and paginated read endpoints using repository, service, and router layers.
- Added public `GET /industries/` pagination and `GET /industries/search` substring search over industry code and English label. Both return `data` and total `count`, support `skip`/`limit`, and cap page size at 200. Registered the router and regenerated the hey-api client.
- Files touched: `backend/app/modules/industry/schemas.py`, `backend/app/modules/industry/repository.py`, `backend/app/modules/industry/service.py`, `backend/app/modules/industry/router.py`, `backend/app/api/router.py`, and generated frontend API client files.
- Architectural decisions: taxonomy is public read-only reference data; query behavior stays in the repository, service delegates, router validates pagination and shapes responses.
- Checks: Ruff check and format passed for touched backend files. Live requests returned 2 paginated records from 830 total and 2 search results for `agriculture`. OpenAPI client generation succeeded from a container-exported spec. Full backend lint was attempted but mypy reported 26 existing errors across organization and AI modules; host-side uv could not create a cache temp file, so checks ran inside Docker.
- Limitations/follow-up: none for the requested API. Search is substring matching and result ordering is label then code.
