# Country and language reference data

- Contributor: razvan
- Task: Select external sources and add country/language models, migrations, seeders, and search/paginated APIs.
- Sources: countries.dev `/countries` API (English name, ISO alpha-2/alpha-3, capital, region, subregion); Glottolog 5.4 languoid CSV archive (Glottocode, ISO 639-3 when assigned, English name, level, family/parent codes, coordinates, country IDs). Glottolog is CC BY 4.0; language API responses include attribution.
- Added country and language read/search APIs at `/countries/`, `/countries/search`, `/languages/`, and `/languages/search`, using repository/service/router layers. Pagination uses `skip`/`limit` and returns `data` plus total `count`.
- Added migrations `9c4a71df2b60` and `a7c3e1b4f902`; the latter aligns the language table with the current Glottolog export. Added idempotent upsert seeders. Language imports are batched at 500 rows to stay below PostgreSQL's parameter limit.
- Files touched: new country and language modules under `backend/app/modules/`; migrations under `backend/app/alembic/versions/`; country/language seeders under `backend/app/alembic/seeders/`; `backend/app/alembic/env.py`; `backend/app/api/router.py`; generated files under `frontend/src/lib/api/generated/`. Updated the existing industry seeder's CLI logging to match the backend lint rules.
- Architectural decisions: global reference records; country identity uses ISO alpha-2/alpha-3; language identity uses Glottocode, with ISO 639-3 nullable. Only Glottolog rows at `level=language` are seeded; language families and dialect entries are excluded. Both APIs are public read-only.
- Checks: applied migration through `a7c3e1b4f902`; country seeder loaded 250 records; Glottolog seeder loaded 8,623 language records. Live requests to all four endpoints returned paginated data and totals. OpenAPI client generation succeeded; focused Ruff check/format and frontend ESLint passed.
- Limitations/follow-up: countries.dev is a third-party API and country names/capital/regions follow its current response. Language catalogue is Glottolog 5.4 and its API responses carry CC BY 4.0 attribution.
