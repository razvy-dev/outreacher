# Campaign product associations

- Contributor: `razvan`
- Task: user-requested wizard step associating the products sold in a campaign; no spec task ID was assigned.

## What changed and why

- Replaced the single product reference on `campaign_input_version` with a many-to-many `campaign_product` association. A campaign can now sell multiple products.
- Added `product_ids` to campaign create/update/read contracts. Create and update require at least one product when the field is supplied, deduplicate IDs, and validate that every product belongs to the current organization.
- Product links are replaced on update without creating a new `campaign_input_version`. Product selection is therefore campaign-level mutable metadata, while original text/source/objective/assets remain immutable input history.
- Added migration `9c1f4a7b2d35_add_campaign_products.py`. It creates `campaign_product`, copies each campaign's latest previous `product_id` into the new table when the product still belongs to the campaign organization, then removes `product_id` from `campaign_input_version`.
- Restructured the campaign wizard to five steps: details, products, original campaign, schedule, calendar. Step 2 is a multi-select product step with empty-selection validation and a link to add a product when the organization has none.
- Removed the old single-product select from the details step and mapped the legacy `?step=3` edit URL to the new schedule step.
- Regenerated the frontend API client from the running OpenAPI service so its generated default base URL is `http://127.0.0.1:8000` rather than a `file://` input artifact.

## Files touched

- `backend/app/modules/campaign/models.py`
- `backend/app/modules/campaign/repository.py`
- `backend/app/modules/campaign/schemas.py`
- `backend/app/modules/campaign/service.py`
- `backend/app/alembic/env.py`
- `backend/app/alembic/versions/9c1f4a7b2d35_add_campaign_products.py`
- `frontend/src/components/campaigns/campaign-products-form.tsx` (new)
- `frontend/src/components/campaigns/campaign-details-form.tsx`
- `frontend/src/components/campaigns/campaign-wizard.tsx`
- `frontend/src/app/(protected)/dashboard/campaigns/[campaignId]/page.tsx`
- `frontend/src/lib/api/generated/`

## Architectural decisions

- Decision requested from Razvan: products can be either single/multiple and either input-version-level or campaign-level. Resolution: **multiple products, campaign-level**.
- Consequence: changing products updates the mutable campaign and does not rewrite input history. Historical input versions no longer retain separate product IDs; the migration preserves the latest prior product as the initial campaign-level link.
- Status: implemented as resolved by the user.

## Checks and Playwright verification

- Targeted backend checks in Docker passed: `mypy app/modules/campaign app/modules/campaign_day` (14 files), `ty check`, `ruff check`, and `ruff format --check` for touched campaign/day/Alembic/router files.
- Frontend `npx tsc --noEmit` and targeted `npx eslint` passed.
- `git diff --check` passed.
- Full `bash scripts/lint.sh` still fails before those checks on 24 pre-existing mypy errors in `app/infrastructure/ai/messages/*`; those files were not touched.
- API validation verified through authenticated browser requests: valid PATCH with two products returned 200 and persisted; an empty list returned 422 validation; a nonexistent product returned 404 `product_not_found`.
- Playwright flow verified as `admin@example.com`:
  - created campaign `25c230fd-3fd4-425d-ab7f-5fcaabbf557c` (`Multi-product browser campaign`) through all five steps;
  - selected both `Browser persistence test product` and `Second persistence product`;
  - schedule `2026-12-20` to `2026-12-22` saved and the calendar opened;
  - after reload, both products were selected again in step 2;
  - removing one product and saving changes left one row in `campaign_product` and still only input version 1;
  - restoring the second product and saving again left two rows in `campaign_product` and still only input version 1.
- PostgreSQL confirmed the two `campaign_product` rows and `count(*) = 1`, `max(version) = 1` for `campaign_input_version`.
- The migration chain was applied locally through head `71bc8a4d5e20`. That final head is the concurrent internationalization migration, not part of this product change; `campaign_product`, `campaign_day_item`, and `campaign_country_generation` all exist after the upgrade.

## Limitations and follow-ups

- For a new campaign, product selections are held in wizard state until step 3 creates the campaign because no campaign row exists before then. For an existing campaign, product changes are sent when the original-campaign step's `Save changes` button is used.
- No automated tests were written, per repository instructions.
- Concurrent campaign internationalization, LangGraph installation, and product-edit page work is present in the same working tree and documented separately; shared files such as campaign models/schemas/service and the generated client contain those unrelated changes too.
