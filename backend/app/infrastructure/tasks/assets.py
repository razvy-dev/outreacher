from pathlib import Path
from uuid import UUID

from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.infrastructure.storage import get_storage_service
from app.infrastructure.tasks.broker import broker
from app.modules.assets.enums import AssetProcessingStatus
from app.modules.assets.repository import AssetRepository
from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization


def _staged_path(staged_filename: str) -> Path:
    if not staged_filename or Path(staged_filename).name != staged_filename:
        raise ValueError("Invalid staged asset filename.")
    return Path(settings.ASSET_STAGING_DIR) / staged_filename


@broker.task(task_name="assets.upload_to_s3", retry_on_error=True)
async def upload_asset_to_s3(asset_id: str, staged_filename: str) -> None:
    staged_path = _staged_path(staged_filename)
    with Session(engine) as session:
        repository = AssetRepository(session)
        asset = repository.get(UUID(asset_id))
        if asset is None:
            staged_path.unlink(missing_ok=True)
            return
        if asset.processing_status == AssetProcessingStatus.READY:
            staged_path.unlink(missing_ok=True)
            return

        organization = session.get(Organization, asset.organization_id)
        if organization is None or organization.deletion_state != DeletionState.ACTIVE:
            asset.processing_status = AssetProcessingStatus.FAILED
            repository.save(asset)
            staged_path.unlink(missing_ok=True)
            return

        asset.processing_status = AssetProcessingStatus.PROCESSING
        repository.save(asset)

        try:
            with staged_path.open("rb") as file_data:
                storage = get_storage_service()
                await storage.upload(
                    key=asset.storage_key,
                    data=file_data,
                    content_type=asset.mime,
                )
            asset.processing_status = AssetProcessingStatus.READY
            repository.save(asset)
        except Exception:
            asset.processing_status = AssetProcessingStatus.FAILED
            repository.save(asset)
            raise

    staged_path.unlink(missing_ok=True)


async def enqueue_asset_upload(*, asset_id: str, staged_filename: str) -> None:
    await upload_asset_to_s3.kiq(asset_id, staged_filename)
