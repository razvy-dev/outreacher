# ISIC industry taxonomy model

- Contributor: razvan
- Task: Add persistence model and Alembic table for the English ISIC Revision 5 industry taxonomy.
- Changed `backend/app/modules/industry/models.py` and added an Alembic migration creating the global, self-referencing taxonomy table. Added an idempotent seeder at `backend/app/alembic/seeders/seed_industries.py` to fetch and upsert the English ISIC Rev. 5 structure from UNSD. The seeder handles the published CSV's Windows-1252 content, actual header names, and section/division hierarchy.
- Files touched: `backend/app/modules/industry/__init__.py`, `backend/app/modules/industry/models.py`, `backend/app/alembic/versions/6a2f9d1c4b80_add_industry_taxonomy_table.py`, `backend/app/alembic/seeders/__init__.py`, `backend/app/alembic/seeders/seed_industries.py`.
- Architectural decisions: global reference taxonomy rather than organization-owned records; ISIC Rev. 5 nodes are hierarchical and keyed by their classification code. No other contributor ownership is affected.
- Checks: `git diff --check` and Python syntax compilation passed. Started the repository PostgreSQL service, ran `alembic upgrade head` inside the backend Compose network (revision `6a2f9d1c4b80`), and ran the seeder successfully. Database verification returned 830 total nodes and 22 roots. The seeder is idempotent; the initial run's encoding/header/hierarchy errors were fixed before the successful run.
- Limitations/follow-up: database access requires the Compose network because `db` is a Compose-only hostname. Add the API/UI lookup when those tasks are assigned.
