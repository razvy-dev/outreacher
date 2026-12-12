import uuid
from datetime import UTC, date, datetime

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.campaign.models import Campaign
from app.modules.campaign.repository import CampaignRepository
from app.modules.campaign_day.enums import CampaignDayItemKind
from app.modules.campaign_day.models import CampaignDayItem
from app.modules.campaign_day.repository import CampaignDayItemRepository
from app.modules.campaign_day.schemas import (
    CampaignDayItemCreate,
    CampaignDayItemPublic,
    CampaignDayItemUpdate,
)
from app.modules.organization.models import Organization

MAX_ITEM_TEXT_LENGTH = 2000


class CampaignDayItemService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = CampaignDayItemRepository(session)
        self.campaign_repository = CampaignRepository(session)

    def list_all(
        self, campaign_id: uuid.UUID, organization: Organization
    ) -> tuple[list[CampaignDayItemPublic], int]:
        campaign = self._get_campaign(campaign_id, organization)
        items = self.repository.list_for_campaign(campaign.id)
        return [self._to_public(item) for item in items], len(items)

    def create(
        self,
        campaign_id: uuid.UUID,
        data: CampaignDayItemCreate,
        organization: Organization,
    ) -> CampaignDayItemPublic:
        campaign = self._get_campaign(campaign_id, organization)
        self._validate_day(campaign, data.day)
        text = self._clean_text(data.text)
        self._validate_done_for_kind(data.kind, data.done)
        item = CampaignDayItem(
            campaign_id=campaign.id,
            day=data.day,
            kind=data.kind,
            text=text,
            done=data.done if data.kind == CampaignDayItemKind.TASK else False,
        )
        try:
            saved = self.repository.save(item)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "campaign_day_item_conflict",
                "Could not save day item due to a database constraint conflict.",
            ) from None
        return self._to_public(saved)

    def update(
        self,
        campaign_id: uuid.UUID,
        item_id: uuid.UUID,
        data: CampaignDayItemUpdate,
        organization: Organization,
    ) -> CampaignDayItemPublic:
        self._get_campaign(campaign_id, organization)
        item = self._get_item(item_id, campaign_id)
        values = data.model_dump(exclude_unset=True)
        if not values:
            raise AppError(
                422,
                "empty_campaign_day_item_update",
                "Provide at least one day item field to update.",
            )
        if any(value is None for value in values.values()):
            raise AppError(
                422,
                "null_campaign_day_item_field",
                "Day item fields cannot be set to null.",
            )
        if item.kind == CampaignDayItemKind.NOTE and "done" in values:
            raise AppError(
                422,
                "invalid_campaign_day_item_done",
                "Notes do not have a completion state.",
            )
        if "text" in values:
            item.text = self._clean_text(str(values["text"]))
        if "done" in values:
            item.done = bool(values["done"])
        item.updated_at = datetime.now(UTC)
        try:
            saved = self.repository.save(item)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "campaign_day_item_conflict",
                "Could not update day item due to a database constraint conflict.",
            ) from None
        return self._to_public(saved)

    def delete(
        self,
        campaign_id: uuid.UUID,
        item_id: uuid.UUID,
        organization: Organization,
    ) -> None:
        self._get_campaign(campaign_id, organization)
        item = self._get_item(item_id, campaign_id)
        self.repository.delete(item)

    def _get_campaign(
        self, campaign_id: uuid.UUID, organization: Organization
    ) -> Campaign:
        campaign = self.campaign_repository.get_for_organization(
            campaign_id, organization.id
        )
        if campaign is None:
            raise AppError(404, "campaign_not_found", "Campaign not found.")
        return campaign

    def _get_item(self, item_id: uuid.UUID, campaign_id: uuid.UUID) -> CampaignDayItem:
        item = self.repository.get_for_campaign(item_id, campaign_id)
        if item is None:
            raise AppError(
                404,
                "campaign_day_item_not_found",
                "Campaign day item not found.",
            )
        return item

    def _validate_day(self, campaign: Campaign, day: date) -> None:
        if campaign.start_date is not None and day < campaign.start_date:
            raise AppError(
                422,
                "campaign_day_outside_schedule",
                "Day items cannot be before the campaign start date.",
            )
        if campaign.end_date is not None and day > campaign.end_date:
            raise AppError(
                422,
                "campaign_day_outside_schedule",
                "Day items cannot be after the campaign end date.",
            )

    def _validate_done_for_kind(self, kind: CampaignDayItemKind, done: bool) -> None:
        if kind == CampaignDayItemKind.NOTE and done:
            raise AppError(
                422,
                "invalid_campaign_day_item_done",
                "Notes do not have a completion state.",
            )

    def _clean_text(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise AppError(
                422,
                "invalid_campaign_day_item_text",
                "Day item text must contain a non-whitespace character.",
            )
        if len(cleaned) > MAX_ITEM_TEXT_LENGTH:
            raise AppError(
                422,
                "invalid_campaign_day_item_text",
                f"Day item text must be at most {MAX_ITEM_TEXT_LENGTH} characters.",
            )
        return cleaned

    def _to_public(self, item: CampaignDayItem) -> CampaignDayItemPublic:
        return CampaignDayItemPublic(
            id=item.id,
            campaign_id=item.campaign_id,
            day=item.day,
            kind=item.kind,
            text=item.text,
            done=item.done,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
