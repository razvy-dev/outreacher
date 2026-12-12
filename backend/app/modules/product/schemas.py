import uuid
from datetime import date
from decimal import Decimal

from pydantic import model_validator
from sqlmodel import Field, SQLModel


class ProductPriceTierCreate(SQLModel):
    start_date: date
    end_date: date
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def validate_dates(self) -> ProductPriceTierCreate:
        if self.start_date > self.end_date:
            raise ValueError("start_date cannot be after end_date")
        return self


class ProductPriceTierPublic(SQLModel):
    id: uuid.UUID
    product_id: uuid.UUID
    start_date: date
    end_date: date
    price: Decimal


class ProductFields(SQLModel):
    name: str = Field(max_length=255)
    description: str
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    event_start: date | None = None
    event_end: date | None = None
    venue: str | None = None
    venue_address: str | None = None

    @model_validator(mode="after")
    def validate_event_dates(self) -> ProductFields:
        if (
            self.event_start is not None
            and self.event_end is not None
            and self.event_start > self.event_end
        ):
            raise ValueError("event_start cannot be after event_end")
        return self


class ProductCreate(ProductFields):
    price_tiers: list[ProductPriceTierCreate] = Field(default_factory=list)


class ProductUpdate(SQLModel):
    name: str | None = Field(default=None, max_length=255)
    description: str | None = None
    price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    event_start: date | None = None
    event_end: date | None = None
    venue: str | None = None
    venue_address: str | None = None
    price_tiers: list[ProductPriceTierCreate] | None = None


class ProductPublic(ProductFields):
    id: uuid.UUID
    organization_id: uuid.UUID
    price_tiers: list[ProductPriceTierPublic] = Field(default_factory=list)


class ProductsPublic(SQLModel):
    data: list[ProductPublic]
    count: int
