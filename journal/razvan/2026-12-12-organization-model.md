# Organization persistence model

- Contributor: razvan
- Task: T01 — add the organization table model and migration for Sebi's onboarding flow.
- Added organization identity, website, industry/country/language references, owning user, onboarding/deletion states, and timestamps. Added the state enums in the organization module and registered organization metadata with Alembic.
- Files touched: `backend/app/modules/organization/models.py`, `backend/app/modules/organization/enums.py`, `backend/app/alembic/env.py`, `backend/app/alembic/versions/b2d4f7a91c30_add_organization_table.py`.
- Architectural decisions: used industry `code`, country `alpha2_code`, and language `glottocode` as foreign key targets, matching current reference-table primary keys; enum storage uses lowercase string values. No additional schema contract was changed.
- Checks: `git diff --check` passed; Python AST parsing passed for all four Python files; migration revision chain was inspected and is linear through `b2d4f7a91c30`.
- Limitations/follow-up: Ruff and Alembic commands could not run because `uv` dependency resolution requires unavailable network access to PyPI. The required startup `git fetch origin` could not update `.git/FETCH_HEAD` because `.git` is read-only in this workspace. Migration was not applied to a database.

## Authenticated organization save endpoint

- Added `POST /organizations/` with an authenticated current-user dependency. The request accepts organization name, URL, and industry/country/language reference keys; `user_id` always comes from the authenticated session.
- Added request/public schemas, service validation, repository reference lookups and persistence, and registered the router. Invalid references and names return structured 422 errors; an integrity race returns a structured 409 error.
- Checks: Python AST parsing passed for the endpoint and API router files; `git diff --check` passed. Runtime/API checks were not run because backend dependency resolution is unavailable offline.
- Architecture note: organizations are not restricted to one per user because the schema has no one-organization-per-user invariant.

## Organization edit and soft delete

- Added authenticated `PATCH /organizations/{organization_id}` and `DELETE /organizations/{organization_id}` endpoints. Both resolve the organization through the authenticated user's ownership; inaccessible and missing records return the same 404.
- Edits validate changed reference keys, reject empty/null updates, and refresh `updated_at`. Soft delete changes `deletion_state` to `deletion_requested` and refreshes `updated_at`; subsequent edits/deletes return 409.
- `updated_at` was already present in the model and initial organization migration from the preceding change, so no additional migration was needed.
- Checks: Python AST parsing passed for all organization module Python files; `git diff --check` passed. Runtime/API checks were not run because no local Ruff executable is installed and uv dependency resolution remains unavailable offline.

## Organization lookup

- Added authenticated `GET /organizations/{organization_id}` through the service and repository ownership lookup. It returns 404 for missing or non-owned organizations and 409 for organizations already marked for deletion.
- Checks: pending syntax and whitespace validation for this incremental change.

## Reference validation ownership

- Moved industry, country, and language existence queries into their respective repositories and added service-level `require_exists` validation with the existing structured 422 errors.
- Updated `OrganizationService` to delegate create and edit reference checks to those services; removed reference-table queries from `OrganizationRepository`.
- Checks: Python AST parsing passed for all touched reference and organization service/repository files; `git diff --check` passed.
