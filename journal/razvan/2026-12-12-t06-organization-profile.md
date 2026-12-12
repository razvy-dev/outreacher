# Organization profile and market selection

- **Contributor**: `razvan`
- **Task**: T06 — organization profile persistence and create flow, assigned to Razvan by the user for this implementation.
- Added one `organization_profile` row per organization with optional description and positioning, plus `organization_profile_market` FK associations. Profile creation accepts selected market UUIDs; the service verifies active organization ownership and validates all market IDs before the repository saves profile and joins atomically.
- Added `POST /organizations/{organization_id}/profile` with authenticated ownership, 201 response, validation for duplicate/oversized market selection, and a response containing selected market IDs.
- Added paginated `GET /markets/` and `GET /markets/search` endpoints with optional taxonomy filter; regenerated the frontend OpenAPI client.
- **Files touched**: `backend/app/modules/market/{repository.py,service.py,schemas.py,router.py}`, `backend/app/modules/organization_profile/`, `backend/app/api/router.py`, `backend/app/alembic/env.py`, `backend/app/alembic/versions/a6c8d4e2f109_add_organization_profile.py`, and `frontend/src/lib/api/generated/`.
- **Architectural decisions**: One profile per organization. Markets are linked through normalized FK associations rather than JSON. Existing `market_country` and `market_industry` associations remain the geographic/industry links; mappings are still empty because IAB does not provide authoritative country/ISIC mappings.
- **Checks**: Migration applied through `a6c8d4e2f109`; database inspection confirmed profile and association tables. OpenAPI generation succeeded and includes the profile endpoint. Market list/search returned expected seeded results. Focused mypy, Ruff check/format, frontend ESLint, and `git diff --check` passed.
- **Limitations and handoff**: No end-to-end profile creation request was made against shared organization data. The profile only captures description, positioning, and markets in this increment; ICP, product facts, and brand guidance remain in their separate modules. Startup `git fetch origin` could not update `.git/FETCH_HEAD` because Git metadata is read-only.
