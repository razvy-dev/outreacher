import uuid
from typing import Any

from pydantic import Field as PydanticField
from sqlmodel import SQLModel

from app.modules.assets.schemas import AssetPublic
from app.modules.brand.enums import SlangLevel


class BrandFields(SQLModel):
    voice: dict[str, Any] | None = None
    slang_level: SlangLevel | None = None
    colors: list[dict[str, str]] = PydanticField(default_factory=list)
    fonts: list[dict[str, Any]] = PydanticField(default_factory=list)
    visual_style: str | None = None


class BrandCreate(BrandFields):
    organization_id: uuid.UUID | None = None


class BrandPublic(BrandFields):
    id: uuid.UUID
    organization_id: uuid.UUID
    logo_asset_ids: list[uuid.UUID]
    brand_guide_asset_id: uuid.UUID | None
    assets: list[AssetPublic]
