# Product and EUR price tier persistence

- **Contributor**: `razvan`
- **Task**: Add product and separate product price-tier models/migration.

## What changed and why

- Added an organization-owned `Product` table with `name`, `description`, `price` (EUR), and event columns `event_start`, `event_end`, `venue`, `venue_latitude`, and `venue_longitude`. Each retained product attribute is a dedicated SQL column.
- Added `ProductPriceTier` with `product_id`, `start_date`, `end_date`, and fixed-point `price` (EUR as specified by the task). The database enforces nonnegative prices and start date not after end date; deleting a product cascades to its price tiers.
- Registered the models with Alembic and added migration `c2d9dadfd7dd`.

## Files touched

- `backend/app/modules/product/__init__.py`
- `backend/app/modules/product/models.py`
- `backend/app/alembic/env.py`
- `backend/app/alembic/versions/c2d9dadfd7dd_add_product_and_price_tier.py`
- `journal/razvan/2026-12-12-product-price-tiers.md`

## Architectural decisions raised to Razvan and resolution/status

- The user explicitly requested a separate EUR price-tier table keyed to a product, and assigned the work to Razvan. Since no product model existed, the parent product table was added for referential integrity. Following clarification, `type`, `currency`, `purchase_urls`, local/payment/refund/stock fields, and event-specific access/package/lineup/age/facility fields are excluded; retained product attributes are dedicated columns rather than JSON.
- Price tiers have no separate currency column because their amount is defined to be EUR. Fixed-point `NUMERIC(12,2)` avoids floating-point money values.

## Checks

- Python AST parsing and SQLModel metadata assertions passed; confirmed the exact product column set, tier decimal scale, product foreign key, and named database checks.
- Focused Ruff lint and format checks passed. `alembic heads` reports the new revision as the only head; `alembic upgrade head --sql` generated valid PostgreSQL DDL through the new migration.
- `git diff --check` passed. The migration was not applied to a live database.

## Known limitations and handoffs

- No product CRUD/API, seed data, or runtime database migration is included.
- Required startup `git fetch origin` could not update `.git/FETCH_HEAD` because Git metadata is read-only.
