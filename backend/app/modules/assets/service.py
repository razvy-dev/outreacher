import hashlib
import uuid
from pathlib import Path
from uuid import uuid4

import anyio
from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.config import settings
from app.core.exceptions import AppError
from app.infrastructure.storage import (
    StorageError,
    build_storage_key,
    get_storage_service,
)
from app.modules.assets.enums import AssetKind, AssetProcessingStatus
from app.modules.assets.models import Asset
from app.modules.assets.repository import AssetRepository
from app.modules.organization.enums import DeletionState
from app.modules.organization.repository import OrganizationRepository
from app.modules.users.models import User


class AssetService:
    def __init__(self, session: Session) -> None:
        self.repository = AssetRepository(session)
        self.organization_repository = OrganizationRepository(session)

    def ensure_upload_allowed(
        self, organization_id: uuid.UUID, current_user: User
    ) -> None:
        organization = self.organization_repository.get_for_user(
            organization_id, current_user.id
        )
        if organization is None:
            raise AppError(404, "organization_not_found", "Organization not found.")
        if organization.deletion_state != DeletionState.ACTIVE:
            raise AppError(
                409, "organization_not_active", "The organization is not active."
            )

    async def create_upload(
        self,
        *,
        organization_id: uuid.UUID,
        current_user: User,
        file: UploadFile,
        kind: AssetKind,
        origin: str,
    ) -> Asset:
        self.ensure_upload_allowed(organization_id, current_user)
        clean_origin = origin.strip()
        if not clean_origin:
            raise AppError(
                422, "invalid_asset_origin", "Asset origin must not be empty."
            )

        mime = (
            (file.content_type or "application/octet-stream")
            .split(";", 1)[0]
            .strip()
            .lower()
        )
        staging_dir = Path(settings.ASSET_STAGING_DIR)
        staging_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        staged_filename = f"{uuid4().hex}.upload"
        staged_path = staging_dir / staged_filename
        checksum_digest = hashlib.sha256()
        size = 0

        try:
            async with await anyio.open_file(staged_path, "wb") as staged_file:
                await anyio.to_thread.run_sync(staged_path.chmod, 0o600)
                while chunk := await file.read(1024 * 1024):
                    size += len(chunk)
                    if size > settings.ASSET_MAX_UPLOAD_BYTES:
                        raise AppError(
                            413,
                            "asset_too_large",
                            "The uploaded file exceeds the size limit.",
                        )
                    checksum_digest.update(chunk)
                    await staged_file.write(chunk)

            asset = Asset(
                organization_id=organization_id,
                storage_key=build_storage_key(
                    prefix=f"organizations/{organization_id}/assets",
                    filename=file.filename,
                    content_type=mime,
                ),
                checksum=checksum_digest.hexdigest(),
                mime=mime,
                size=size,
                kind=kind,
                origin=clean_origin,
                processing_status=AssetProcessingStatus.PENDING,
            )

            try:
                saved_asset = self.repository.save(asset)
            except IntegrityError:
                self.repository.rollback()
                raise AppError(
                    409,
                    "asset_storage_key_conflict",
                    "An asset with this storage key already exists.",
                ) from None

            saved_asset.processing_status = AssetProcessingStatus.PROCESSING
            self.repository.save(saved_asset)

            try:
                storage = get_storage_service()
                with staged_path.open("rb") as file_data:
                    await storage.upload(
                        key=saved_asset.storage_key,
                        data=file_data,
                        content_type=saved_asset.mime,
                    )
            except StorageError:
                saved_asset.processing_status = AssetProcessingStatus.FAILED
                self.repository.save(saved_asset)
                raise
            except Exception as exc:
                saved_asset.processing_status = AssetProcessingStatus.FAILED
                self.repository.save(saved_asset)
                raise AppError(
                    503,
                    "asset_upload_failed",
                    "The asset could not be uploaded to storage.",
                ) from exc

            saved_asset.processing_status = AssetProcessingStatus.READY
            return self.repository.save(saved_asset)
        finally:
            staged_path.unlink(missing_ok=True)

    async def get_url(self, asset_id: uuid.UUID, current_user: User) -> tuple[str, int]:
        asset = self.get(asset_id, current_user)
        if asset.processing_status != AssetProcessingStatus.READY:
            raise AppError(
                409,
                "asset_not_ready",
                "The asset is not available until its storage upload completes.",
            )

        expires_in = settings.STORAGE_PRESIGNED_URL_EXPIRE_SECONDS
        url = await get_storage_service().get_presigned_url(
            key=asset.storage_key, expires_in=expires_in
        )
        return url, expires_in

    def get(self, asset_id: uuid.UUID, current_user: User) -> Asset:
        asset = self.repository.get_for_user(asset_id, current_user.id)
        if asset is None:
            raise AppError(404, "asset_not_found", "Asset not found.")
        organization = self.organization_repository.get_for_user(
            asset.organization_id, current_user.id
        )
        if organization is None:
            raise AppError(404, "asset_not_found", "Asset not found.")
        if organization.deletion_state != DeletionState.ACTIVE:
            raise AppError(
                409, "organization_not_active", "The organization is not active."
            )
        return asset
