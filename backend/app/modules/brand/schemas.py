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


class BrandUpdate(SQLModel):
    """JSON part of `PATCH /brands/{brand_id}`; omitted fields are kept."""

    voice: dict[str, Any] | None = None
    slang_level: SlangLevel | None = None
    colors: list[dict[str, str]] | None = None
    fonts: list[dict[str, Any]] | None = None
    visual_style: str | None = None
    remove_logo_asset_ids: list[uuid.UUID] = PydanticField(default_factory=list)
    remove_font_asset_ids: list[uuid.UUID] = PydanticField(default_factory=list)
    remove_brand_guide: bool = False


class BrandCreate(BrandFields):
    organization_id: uuid.UUID | None = None


class BrandPublic(BrandFields):
    id: uuid.UUID
    organization_id: uuid.UUID
    logo_asset_ids: list[uuid.UUID]
    font_asset_ids: list[uuid.UUID] = PydanticField(default_factory=list)
    brand_guide_asset_id: uuid.UUID | None
    assets: list[AssetPublic]
