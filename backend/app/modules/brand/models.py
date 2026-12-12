import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Column, Enum
from sqlmodel import Field, SQLModel

from app.modules.brand.enums import SlangLevel


def enum_column(enum_type: type[StrEnum]) -> Column[Any]:
    return Column(
        Enum(
            enum_type,
            name=f"brand_{enum_type.__name__.lower()}",
            native_enum=False,
            values_callable=lambda members: [item.value for item in members],
        ),
        nullable=True,
    )


class Brand(SQLModel, table=True):
    __tablename__ = "brand"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", unique=True, index=True
    )
    voice: dict[str, Any] | None = Field(default=None, sa_type=JSON)
    slang_level: SlangLevel | None = Field(default=None, sa_column=enum_column(SlangLevel))
    colors: list[dict[str, str]] = Field(default_factory=list, sa_type=JSON)
    fonts: list[dict[str, Any]] = Field(default_factory=list, sa_type=JSON)
    # Asset ids as strings: a JSON column cannot serialize UUID objects.
    logo_asset_ids: list[str] = Field(default_factory=list, sa_type=JSON)
    font_asset_ids: list[str] = Field(default_factory=list, sa_type=JSON)
    brand_guide_asset_id: uuid.UUID | None = Field(
        default=None, foreign_key="asset.id"
    )
    visual_style: str | None = Field(default=None)
