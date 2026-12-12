import uuid

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.assets.enums import AssetKind
from app.modules.assets.models import Asset
from app.modules.assets.schemas import AssetPublic
from app.modules.assets.service import AssetService
from app.modules.brand.models import Brand
from app.modules.brand.repository import BrandRepository
from app.modules.brand.schemas import BrandCreate, BrandPublic
from app.modules.organization.enums import DeletionState
from app.modules.organization.repository import OrganizationRepository
from app.modules.users.models import User


class BrandService:
    def __init__(self, session: Session) -> None:
        self.repository = BrandRepository(session)
        self.organization_repository = OrganizationRepository(session)
        self.asset_service = AssetService(session)

    async def create(
        self,
        data: BrandCreate,
        current_user: User,
        *,
        logo_files: list[UploadFile],
        font_files: list[UploadFile],
        brand_guide_file: UploadFile | None,
    ) -> BrandPublic:
        organization = self.organization_repository.get_for_user(
            data.organization_id, current_user.id
        )
        if organization is None:
            raise AppError(404, "organization_not_found", "Organization not found.")
        if organization.deletion_state != DeletionState.ACTIVE:
            raise AppError(
                409, "organization_not_active", "The organization is not active."
            )

        if self.repository.exists_for_organization(data.organization_id):
            raise AppError(
                409,
                "brand_already_exists",
                "A brand profile already exists for this organization.",
            )

        created_assets: list[Asset] = []
        try:
            for file in logo_files:
                created_assets.append(
                    await self.asset_service.create_upload(
                        organization_id=data.organization_id,
                        current_user=current_user,
                        file=file,
                        kind=AssetKind.LOGO,
                        origin=file.filename or "Brand logo",
                    )
                )
            for file in font_files:
                created_assets.append(
                    await self.asset_service.create_upload(
                        organization_id=data.organization_id,
                        current_user=current_user,
                        file=file,
                        kind=AssetKind.FONT,
                        origin=file.filename or "Brand font",
                    )
                )

            guide_asset: Asset | None = None
            if brand_guide_file is not None:
                guide_asset = await self.asset_service.create_upload(
                    organization_id=data.organization_id,
                    current_user=current_user,
                    file=brand_guide_file,
                    kind=AssetKind.BRAND_GUIDE,
                    origin=brand_guide_file.filename or "Brand guide",
                )
                created_assets.append(guide_asset)

            brand = Brand(
                organization_id=data.organization_id,
                voice=data.voice,
                slang_level=data.slang_level,
                colors=data.colors,
                fonts=data.fonts,
                logo_asset_ids=[
                    str(asset.id)
                    for asset in created_assets
                    if asset.kind == AssetKind.LOGO
                ],
                brand_guide_asset_id=guide_asset.id if guide_asset else None,
                visual_style=data.visual_style,
            )
            self.repository.save(brand)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "brand_already_exists",
                "A brand profile already exists for this organization.",
            ) from None

        return BrandPublic(
            organization_id=brand.organization_id,
            voice=brand.voice,
            slang_level=brand.slang_level,
            colors=brand.colors,
            fonts=brand.fonts,
            visual_style=brand.visual_style,
            id=brand.id,
            logo_asset_ids=[uuid.UUID(item) for item in brand.logo_asset_ids],
            brand_guide_asset_id=brand.brand_guide_asset_id,
            assets=[
                AssetPublic.model_validate(asset, from_attributes=True)
                for asset in created_assets
            ],
        )
