# IAB market taxonomies

- **Contributor**: `razvan`
- **Task**: T18 taxonomy foundation; add IAB taxonomy models, migration, and seeders for inspection.
- Added a shared market taxonomy model for IAB Content Taxonomy 3.1 and Audience Taxonomy 1.1, preserving source code, taxonomy version, hierarchy, and source URL. Added many-to-many country and ISIC industry association tables with foreign keys.
- Added an idempotent seeder that fetches the two official machine-readable TSV files and assigns stable UUIDs to taxonomy nodes.
- **Files touched**: `backend/app/modules/market/__init__.py`, `backend/app/modules/market/models.py`, `backend/app/alembic/env.py`, `backend/app/alembic/versions/f1a6c8d3e902_add_market_taxonomies.py`, `backend/app/alembic/seeders/seed_markets.py`.
- **Architectural decisions**: Kept content categories and audience segments in one global `market` hierarchy, distinguished by taxonomy key/version. Country and industry relationships are many-to-many; IAB does not ship authoritative mappings from its taxonomy nodes to ISIC industries or countries, so no such links were fabricated. Existing `country` and `industry` records remain separate.
- **Checks**: Alembic upgrade succeeded through `f1a6c8d3e902`. Seeder loaded 704 content nodes and 1,558 audience nodes. Database verification showed 37 and 3 roots respectively; country/industry association tables are empty pending curated mappings. Ruff check/format, Python syntax parsing, and `git diff --check` passed.
- **Limitations and handoff**: Taxonomy nodes are seeded; country and industry mappings still need curation or an authoritative mapping source. Startup `git fetch origin` could not update `.git/FETCH_HEAD` because Git metadata is read-only. Docker database operations required elevated sandbox access.
