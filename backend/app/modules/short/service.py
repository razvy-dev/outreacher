import logging
import uuid
from datetime import UTC, datetime

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.exceptions import AppError
from app.infrastructure.storage import get_storage_service
from app.infrastructure.tasks.shorts import enqueue_short_transcription
from app.modules.assets.enums import AssetKind
from app.modules.assets.models import Asset
from app.modules.assets.service import AssetService
from app.modules.campaign.repository import CampaignRepository
from app.modules.organization.models import Organization
from app.modules.short.models import Short
from app.modules.short.repository import ShortRepository
from app.modules.short.schemas import ShortPublic, ShortUpdate
from app.modules.users.models import User

logger = logging.getLogger(__name__)

SHORT_ASSET_ORIGIN = "short_upload"


class ShortService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = ShortRepository(session)
        self.campaign_repository = CampaignRepository(session)

    async def create(
        self,
        *,
        organization: Organization,
        current_user: User,
        campaign_id: uuid.UUID,
        name: str,
        date: datetime | None,
        file: UploadFile,
    ) -> ShortPublic:
        # Validate everything up front: AssetService.create_upload commits on its
        # own, so a later failure would leave an orphan asset behind.
        cleaned_name = self._clean_name(name)
        self._ensure_campaign(campaign_id, organization)
        content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
        if not content_type.startswith("video/"):
            raise AppError(
                422,
                "invalid_short_file",
                "A short must be a video file (content type video/*).",
            )

        asset = await AssetService(self.session).create_upload(
            organization_id=organization.id,
            current_user=current_user,
            file=file,
            kind=AssetKind.VIDEO,
            origin=SHORT_ASSET_ORIGIN,
        )

        short = Short(campaign_id=campaign_id, asset_id=asset.id, name=cleaned_name)
        if date is not None:
            short.date = self._as_utc(date)
        try:
            short = self.repository.save(short)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "short_conflict",
                "Could not save short due to a database constraint conflict.",
            ) from None
        # Enqueue only after the short row is committed. A queue failure must not
        # fail the upload: the short simply keeps transcript = NULL.
        try:
            await enqueue_short_transcription(short_id=str(short.id))
        except Exception:
            logger.exception("Could not enqueue transcription for short %s", short.id)
        return self._to_public(short, asset)

    def list_all(
        self,
        organization: Organization,
        campaign_id: uuid.UUID | None = None,
    ) -> tuple[list[ShortPublic], int]:
        if campaign_id is not None:
            self._ensure_campaign(campaign_id, organization)
        rows = self.repository.list_for_organization(organization.id, campaign_id)
        return [self._to_public(short, asset) for short, asset in rows], len(rows)

    def get(self, short_id: uuid.UUID, organization: Organization) -> ShortPublic:
        short, asset = self._get_record(short_id, organization)
        return self._to_public(short, asset)

    async def get_url(
        self,
        short_id: uuid.UUID,
        organization: Organization,
        current_user: User,
    ) -> tuple[Short, str, int]:
        short, _ = self._get_record(short_id, organization)
        url, expires_in = await AssetService(self.session).get_url(
            short.asset_id, current_user
        )
        return short, url, expires_in

    def update(
        self,
        short_id: uuid.UUID,
        data: ShortUpdate,
        organization: Organization,
    ) -> ShortPublic:
        short, asset = self._get_record(short_id, organization)
        values = data.model_dump(exclude_unset=True)
        if not values:
            raise AppError(
                422, "empty_short_update", "Provide at least one short field to update."
            )
        if any(value is None for value in values.values()):
            raise AppError(
                422, "null_short_field", "Short fields cannot be set to null."
            )
        if "name" in values:
            short.name = self._clean_name(values["name"])
        if "date" in values:
            short.date = self._as_utc(values["date"])
        short = self.repository.save(short)
        return self._to_public(short, asset)

    async def delete(self, short_id: uuid.UUID, organization: Organization) -> None:
        _, asset = self._get_record(short_id, organization)
        storage_key = asset.storage_key
        # Deleting the asset cascades to the short row in the database.
        self.repository.delete_asset(asset)
        try:
            await get_storage_service().delete(key=storage_key)
        except Exception:
            logger.exception("Could not delete bucket object %s", storage_key)

    def _get_record(
        self, short_id: uuid.UUID, organization: Organization
    ) -> tuple[Short, Asset]:
        record = self.repository.get_for_organization(short_id, organization.id)
        if record is None:
            raise AppError(404, "short_not_found", "Short not found.")
        return record

    def _ensure_campaign(
        self, campaign_id: uuid.UUID, organization: Organization
    ) -> None:
        campaign = self.campaign_repository.get_for_organization(
            campaign_id, organization.id
        )
        if campaign is None:
            raise AppError(404, "campaign_not_found", "Campaign not found.")

    def _as_utc(self, value: datetime) -> datetime:
        # SQLModel rejects naive datetimes; treat them as UTC.
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value

    def _clean_name(self, value: object) -> str:
        cleaned = str(value).strip()
        if not cleaned:
            raise AppError(
                422,
                "invalid_short_name",
                "Short name must contain a non-whitespace character.",
            )
        if len(cleaned) > 255:
            raise AppError(
                422, "invalid_short_name", "Short name must be at most 255 characters."
            )
        return cleaned

    def _to_public(self, short: Short, asset: Asset) -> ShortPublic:
        return ShortPublic(
            id=short.id,
            campaign_id=short.campaign_id,
            asset_id=short.asset_id,
            name=short.name,
            date=short.date,
            transcript=short.transcript,
            mime=asset.mime,
            size=asset.size,
            processing_status=asset.processing_status,
        )
