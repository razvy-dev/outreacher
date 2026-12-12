# 2026-12-12 — T18 phase 1: interest taxonomy models, migration and seed

- Contributor: razvan
- Task: T18 (M3.3) — phase 1 of the cross-country interest knowledge pipeline (see the phased plan agreed with Razvan): canonical interest entities, per-language/country aliases and country-specific social-role versions.

## What changed and why

- New module `backend/app/modules/interests/` (models only, no router/service yet — those follow in later phases with matching/scoring).
- `interest_entity`: canonical global entity with optional unique `wikidata_qid` (all null in seed — no QIDs guessed) and canonical name/description.
- `interest_term`: aliases with BCP-47 primary `language_tag`, optional `country_code` FK, `is_primary`; unique `(entity_id, term, language_tag, country_code)`.
- `interest_role_version`: country-specific role with the six controlled attributes from technical spec §6.1 (`social_context`, `setting`, `participation`, `season`, `spend_context`, `motivation`), `version` + unique `(entity_id, country_code, version)`, `status` (draft/reviewed/superseded), `evidence_ids` JSON (empty until T09 finding tables exist), nullable `embedding_model`/`embedding` for the phase-4 matching pipeline, and `reviewed_by`/`reviewed_at` FK to `user`.
- Alembic migration `9ab92b1646ca` on top of head `c5f2a8d1e9b7` (creator); models registered in `app/alembic/env.py`.
- Seeder `app/alembic/seeders/seed_interests.py`: deterministic UUIDv5 IDs, PostgreSQL upserts keyed on primary keys (PK targets, not the composite unique — NULL `country_code` terms never fire composite conflicts), idempotent across repeated runs.

## Seed content (pilot countries US, RO, DE, FR — chosen by Razvan)

8 entities / 41 terms / 20 role versions: association football (all 4 countries), American football (US), Black Friday (all 4), Thanksgiving (US), Christmas markets (DE/RO/FR/US), Oktoberfest (DE), Martisor (RO), home/café coffee culture (all 4). This set deliberately includes same-entity different-role (football), adopted-variant (Black Friday), no-equivalent (Thanksgiving, Martisor) and origin-only (Oktoberfest, American football) cases for the equivalence demos.

## Architectural decisions

- **Draft status:** all seeded roles are `status='draft'` per spec §6.1 — AI-authored role text stays provisional until human review promotes it (`reviewed_by`/`reviewed_at` remain null). Promotion flow is a later phase; local-market human reviewer still to be identified (cross-cutting responsibility table).
- **Global public taxonomy:** entities/terms/roles are org-independent, matching the spec's "global read-only taxonomy" boundary. No `org_id` columns.
- **Autogenerate cleanup:** Alembic autogenerate emitted spurious diffs (brand unique index, TIMESTAMP→UTCDateTime type changes on creator/organization_knowledge/organization_profile, content TEXT→AutoString) unrelated to this change; the committed migration contains only the three interest tables, and no other module's schema was touched.
- **No router/service in this slice:** phase 1 is persistence + seed only, mirroring the creator-model precedent.

## Files touched

- `backend/app/modules/interests/__init__.py`, `backend/app/modules/interests/models.py` (new)
- `backend/app/alembic/versions/9ab92b1646ca_add_interest_entity_term_role_tables.py` (new)
- `backend/app/alembic/seeders/seed_interests.py` (new)
- `backend/app/alembic/env.py` (import registration only; the uncommitted creator import and pre-existing I001 lint are untouched)

## Checks

- `alembic upgrade head` applied; `alembic current` = `9ab92b1646ca (head)`; single head (creator migration `c5f2a8d1e9b7` is its parent).
- Seeder run three times: stable counts 8 entities / 41 terms / 20 role versions; per-country roles US 6, RO 5, DE 5, FR 4, all `draft`. FKs to `country.alpha2_code` and `user.id` satisfied.
- `ruff check` and `ruff format --check` pass on the interests module and seeder; `mypy` and `ty` pass on `app/modules/interests`. Pre-existing `ruff` I001 on `app/alembic/env.py` exists at HEAD and is not from this change.
- `git diff --check` passed. `git fetch origin` succeeded (branch `razvan2`; creator-model work uncommitted in the tree was left untouched).
- No automated tests added per repository instructions; verification was migration + seeder + DB inspection.

## Limitations, follow-ups and handoffs

- Wikidata QIDs all null — need verified lookup before populating; do not guess.
- Role descriptions are qualitative and unsourced until T09 findings exist; `evidence_ids` empty by design.
- Seed data authored by the agent — needs Razvan's human review to flip status to `reviewed`, and ultimately a target-market reviewer per the spec's cross-cutting responsibilities.
- Next phases: phase 2 fetch layer (T17 adapters, `source_record`/`raw_payload`), phase 3 normalization (`interest_observation`), phase 4 matching/scoring (`interests_match`/`interests_equivalents` using the reserved embedding columns), phase 5 reuse + REST/MCP surfaces.
- Sebi: no UI work needed yet; country/language pickers already exist.
- The migration file was created root-owned by Docker; ownership fixed via `docker compose exec backend chown`.
