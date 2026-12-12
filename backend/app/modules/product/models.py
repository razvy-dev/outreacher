import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Numeric
from sqlmodel import Field, SQLModel


class Product(SQLModel, table=True):
    __tablename__ = "product"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_product_price_nonnegative"),
        CheckConstraint(
            "event_start IS NULL OR event_end IS NULL OR event_start <= event_end",
            name="ck_product_event_dates_ordered",
        ),
        CheckConstraint(
            "venue_latitude IS NULL OR (venue_latitude >= -90 AND venue_latitude <= 90)",
            name="ck_product_venue_latitude_range",
        ),
        CheckConstraint(
            "venue_longitude IS NULL OR (venue_longitude >= -180 AND venue_longitude <= 180)",
            name="ck_product_venue_longitude_range",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    name: str = Field(max_length=255)
    description: str
    price: Decimal = Field(sa_type=Numeric(12, 2))
    event_start: date | None = None
    event_end: date | None = None
    venue: str | None = None
    venue_latitude: float | None = None
    venue_longitude: float | None = None


class ProductPriceTier(SQLModel, table=True):
    __tablename__ = "product_price_tier"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_product_price_tier_price_nonnegative"),
        CheckConstraint(
            "start_date <= end_date", name="ck_product_price_tier_dates_ordered"
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    product_id: uuid.UUID = Field(
        foreign_key="product.id", index=True, ondelete="CASCADE"
    )
    start_date: date
    end_date: date
    price: Decimal = Field(sa_type=Numeric(12, 2))
