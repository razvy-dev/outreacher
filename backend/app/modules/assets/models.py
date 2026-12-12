import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import Column, Enum
from sqlmodel import Field, SQLModel

from app.modules.assets.enums import AssetKind, AssetProcessingStatus


def enum_column(enum_type: type[StrEnum]) -> Column[Any]:
    return Column(
        Enum(
            enum_type,
            name=f"asset_{enum_type.__name__.lower()}",
            native_enum=False,
            values_callable=lambda members: [item.value for item in members],
        ),
        nullable=False,
    )


class Asset(SQLModel, table=True):
    __tablename__ = "asset"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    storage_key: str = Field(max_length=1024, unique=True)
    checksum: str = Field(max_length=128)
    mime: str = Field(max_length=255)
    size: int = Field(ge=0)
    duration: int | None = Field(default=None, ge=0)
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)
    kind: AssetKind = Field(sa_column=enum_column(AssetKind))
    origin: str = Field(max_length=2048)
    processing_status: AssetProcessingStatus = Field(
        default=AssetProcessingStatus.PENDING,
        sa_column=enum_column(AssetProcessingStatus),
    )
