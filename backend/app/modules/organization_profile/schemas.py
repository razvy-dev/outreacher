import uuid
from datetime import datetime

from pydantic import Field, field_validator
from sqlmodel import SQLModel


class OrganizationProfileCreate(SQLModel):
    description: str | None = Field(default=None, max_length=10000)
    positioning: str | None = Field(default=None, max_length=5000)
    market_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)

    @field_validator("market_ids")
    @classmethod
    def market_ids_must_be_unique(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(value)) != len(value):
            raise ValueError("market_ids must not contain duplicates")
        return value


class OrganizationProfileUpdate(SQLModel):
    description: str | None = Field(default=None, max_length=10000)
    positioning: str | None = Field(default=None, max_length=5000)
    market_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)

    @field_validator("market_ids")
    @classmethod
    def market_ids_must_be_unique(
        cls, value: list[uuid.UUID] | None
    ) -> list[uuid.UUID] | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError("market_ids must not contain duplicates")
        return value


class OrganizationProfilePublic(SQLModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    description: str | None
    positioning: str | None
    market_ids: list[uuid.UUID]
    created_at: datetime
    updated_at: datetime
