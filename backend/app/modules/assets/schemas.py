import uuid

from sqlmodel import SQLModel

from app.modules.assets.enums import AssetKind, AssetProcessingStatus


class AssetPublic(SQLModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    checksum: str
    mime: str
    size: int
    duration: int | None
    width: int | None
    height: int | None
    kind: AssetKind
    origin: str
    processing_status: AssetProcessingStatus


class AssetURLPublic(SQLModel):
    asset_id: uuid.UUID
    url: str
    expires_in: int
