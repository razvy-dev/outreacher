import uuid
from typing import Any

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
from app.modules.brand.schemas import BrandCreate, BrandPublic, BrandUpdate
from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization
from app.modules.organization.repository import OrganizationRepository
from app.modules.organization.service import OrganizationService
from app.modules.users.models import User


class BrandService:
    def __init__(self, session: Session) -> None:
        self.repository = BrandRepository(session)
        self.organization_repository = OrganizationRepository(session)
        self.organization_service = OrganizationService(session)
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
        organization = self.organization_service.resolve_for_user(
            data.organization_id, current_user
        )
        organization_id = organization.id

        if self.repository.exists_for_organization(organization_id):
            raise AppError(
                409,
                "brand_already_exists",
                "A brand profile already exists for this organization.",
            )

        self._validate_font_entries(
            data.fonts, len(font_files), allowed_asset_ids=set()
        )

        try:
            logos = await self._upload_all(
                organization_id, current_user, logo_files, AssetKind.LOGO
            )
            fonts = await self._upload_all(
                organization_id, current_user, font_files, AssetKind.FONT
            )
            guide_asset = await self._upload_guide(
                organization_id, current_user, brand_guide_file
            )

            brand = Brand(
                organization_id=organization_id,
                voice=data.voice,
                slang_level=data.slang_level,
                colors=data.colors,
                fonts=self._link_font_entries(data.fonts, fonts),
                logo_asset_ids=[str(asset.id) for asset in logos],
                font_asset_ids=[str(asset.id) for asset in fonts],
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

        return self._to_public(brand)

    def get_for_organization(
        self, organization_id: uuid.UUID, current_user: User
    ) -> BrandPublic:
        self._get_organization(organization_id, current_user)
        brand = self.repository.get_by_organization(organization_id)
        if brand is None:
            raise AppError(
                404, "brand_not_found", "This organization has no brand profile yet."
            )
        return self._to_public(brand)

    async def update(
        self,
        brand_id: uuid.UUID,
        data: BrandUpdate,
        current_user: User,
        *,
        logo_files: list[UploadFile],
        font_files: list[UploadFile],
        brand_guide_file: UploadFile | None,
    ) -> BrandPublic:
        brand = self.repository.get(brand_id)
        if brand is None:
            raise AppError(404, "brand_not_found", "Brand not found.")
        try:
            self._get_organization(brand.organization_id, current_user)
        except AppError as exc:
            if exc.status_code == 404:
                raise AppError(404, "brand_not_found", "Brand not found.") from None
            raise

        values = data.model_dump(
            exclude_unset=True,
            exclude={
                "remove_logo_asset_ids",
                "remove_font_asset_ids",
                "remove_brand_guide",
            },
        )
        for key in ("colors", "fonts"):
            if key in values and values[key] is None:
                raise AppError(
                    422,
                    "null_brand_field",
                    f"{key} cannot be null; send an empty list to clear it.",
                )
        if "visual_style" in values:
            values["visual_style"] = (values["visual_style"] or "").strip() or None

        has_file_changes = bool(
            logo_files
            or font_files
            or brand_guide_file
            or data.remove_logo_asset_ids
            or data.remove_font_asset_ids
            or data.remove_brand_guide
        )
        if not values and not has_file_changes:
            raise AppError(
                422, "empty_brand_update", "Provide at least one brand change."
            )

        removed_logos = {str(item) for item in data.remove_logo_asset_ids}
        removed_fonts = {str(item) for item in data.remove_font_asset_ids}
        unknown = (removed_logos - set(brand.logo_asset_ids)) | (
            removed_fonts - set(brand.font_asset_ids)
        )
        if unknown:
            raise AppError(
                422,
                "invalid_brand_asset",
                "One or more files to remove do not belong to this brand.",
            )

        kept_font_ids = set(brand.font_asset_ids) - removed_fonts
        if "fonts" in values:
            self._validate_font_entries(
                values["fonts"], len(font_files), allowed_asset_ids=kept_font_ids
            )

        new_logos = await self._upload_all(
            brand.organization_id, current_user, logo_files, AssetKind.LOGO
        )
        new_fonts = await self._upload_all(
            brand.organization_id, current_user, font_files, AssetKind.FONT
        )
        new_guide = await self._upload_guide(
            brand.organization_id, current_user, brand_guide_file
        )

        if "fonts" in values:
            values["fonts"] = self._link_font_entries(values["fonts"], new_fonts)
        elif removed_fonts:
            # Entries pointing at removed files must not keep a dangling id.
            values["fonts"] = [
                {k: v for k, v in entry.items() if k != "asset_id"}
                if entry.get("asset_id") in removed_fonts
                else entry
                for entry in brand.fonts
            ]
        brand.sqlmodel_update(values)
        # Reassign (not mutate) the JSON lists so SQLAlchemy sees the change.
        brand.logo_asset_ids = [
            item for item in brand.logo_asset_ids if item not in removed_logos
        ] + [str(asset.id) for asset in new_logos]
        brand.font_asset_ids = [
            item for item in brand.font_asset_ids if item not in removed_fonts
        ] + [str(asset.id) for asset in new_fonts]
        if new_guide is not None:
            brand.brand_guide_asset_id = new_guide.id
        elif data.remove_brand_guide:
            brand.brand_guide_asset_id = None

        try:
            self.repository.save(brand)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "brand_reference_conflict",
                "A referenced record changed while the brand was being saved.",
            ) from None
        return self._to_public(brand)

    @staticmethod
    def _validate_font_entries(
        entries: list[dict[str, Any]],
        file_count: int,
        *,
        allowed_asset_ids: set[str],
    ) -> None:
        """Check font links before anything is uploaded.

        An entry may carry `file_index` (position in `font_files`) or an
        `asset_id` of a font file already saved with this brand, never both.
        """
        used_indexes: set[int] = set()
        for entry in entries:
            asset_id = entry.get("asset_id")
            index = entry.get("file_index")
            if asset_id is not None and index is not None:
                raise AppError(
                    422,
                    "invalid_brand_asset",
                    "A font cannot have both an asset_id and a file_index.",
                )
            if asset_id is not None and (
                not isinstance(asset_id, str) or asset_id not in allowed_asset_ids
            ):
                raise AppError(
                    422,
                    "invalid_brand_asset",
                    "A font references a file that does not belong to this brand.",
                )
            if index is not None:
                if (
                    isinstance(index, bool)
                    or not isinstance(index, int)
                    or not 0 <= index < file_count
                    or index in used_indexes
                ):
                    raise AppError(
                        422,
                        "invalid_brand_asset",
                        "A font references a missing or repeated font file.",
                    )
                used_indexes.add(index)

    @staticmethod
    def _link_font_entries(
        entries: list[dict[str, Any]], uploaded: list[Asset]
    ) -> list[dict[str, Any]]:
        """Replace `file_index` with the id of the uploaded asset."""
        linked: list[dict[str, Any]] = []
        for entry in entries:
            item = {k: v for k, v in entry.items() if k != "file_index"}
            index = entry.get("file_index")
            if index is not None:
                item["asset_id"] = str(uploaded[index].id)
            linked.append(item)
        return linked

    def _get_organization(
        self, organization_id: uuid.UUID, current_user: User
    ) -> Organization:
        organization = self.organization_repository.get_for_user(
            organization_id, current_user.id
        )
        if organization is None:
            raise AppError(404, "organization_not_found", "Organization not found.")
        if organization.deletion_state != DeletionState.ACTIVE:
            raise AppError(
                409, "organization_not_active", "The organization is not active."
            )
        return organization

    async def _upload_all(
        self,
        organization_id: uuid.UUID,
        current_user: User,
        files: list[UploadFile],
        kind: AssetKind,
    ) -> list[Asset]:
        fallback = {AssetKind.LOGO: "Brand logo", AssetKind.FONT: "Brand font"}
        return [
            await self.asset_service.create_upload(
                organization_id=organization_id,
                current_user=current_user,
                file=file,
                kind=kind,
                origin=file.filename or fallback.get(kind, "Brand file"),
            )
            for file in files
        ]

    async def _upload_guide(
        self,
        organization_id: uuid.UUID,
        current_user: User,
        file: UploadFile | None,
    ) -> Asset | None:
        if file is None:
            return None
        return await self.asset_service.create_upload(
            organization_id=organization_id,
            current_user=current_user,
            file=file,
            kind=AssetKind.BRAND_GUIDE,
            origin=file.filename or "Brand guide",
        )

    def _to_public(self, brand: Brand) -> BrandPublic:
        logo_ids = [uuid.UUID(item) for item in brand.logo_asset_ids]
        font_ids = [uuid.UUID(item) for item in brand.font_asset_ids]
        guide_ids = [brand.brand_guide_asset_id] if brand.brand_guide_asset_id else []
        assets = self.repository.get_assets([*logo_ids, *font_ids, *guide_ids])
        return BrandPublic(
            organization_id=brand.organization_id,
            voice=brand.voice,
            slang_level=brand.slang_level,
            colors=brand.colors,
            fonts=brand.fonts,
            visual_style=brand.visual_style,
            id=brand.id,
            logo_asset_ids=logo_ids,
            font_asset_ids=font_ids,
            brand_guide_asset_id=brand.brand_guide_asset_id,
            assets=[
                AssetPublic.model_validate(asset, from_attributes=True)
                for asset in assets
            ],
        )
