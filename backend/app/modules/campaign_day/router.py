import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentOrganization, SessionDep
from app.core.schemas import Message
from app.modules.campaign_day.schemas import (
    CampaignDayItemCreate,
    CampaignDayItemPublic,
    CampaignDayItemsPublic,
    CampaignDayItemUpdate,
)
from app.modules.campaign_day.service import CampaignDayItemService

router = APIRouter(
    prefix="/campaigns/{campaign_id}/day-items",
    tags=["campaign-day-items"],
)


@router.get("/", response_model=CampaignDayItemsPublic)
def list_campaign_day_items(
    campaign_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> CampaignDayItemsPublic:
    records, count = CampaignDayItemService(session).list_all(
        campaign_id, current_organization
    )
    return CampaignDayItemsPublic(data=records, count=count)


@router.post(
    "/", response_model=CampaignDayItemPublic, status_code=status.HTTP_201_CREATED
)
def create_campaign_day_item(
    campaign_id: uuid.UUID,
    session: SessionDep,
    data: CampaignDayItemCreate,
    current_organization: CurrentOrganization,
) -> CampaignDayItemPublic:
    return CampaignDayItemService(session).create(
        campaign_id, data, current_organization
    )


@router.patch("/{item_id}", response_model=CampaignDayItemPublic)
def update_campaign_day_item(
    campaign_id: uuid.UUID,
    item_id: uuid.UUID,
    session: SessionDep,
    data: CampaignDayItemUpdate,
    current_organization: CurrentOrganization,
) -> CampaignDayItemPublic:
    return CampaignDayItemService(session).update(
        campaign_id, item_id, data, current_organization
    )


@router.delete("/{item_id}", response_model=Message)
def delete_campaign_day_item(
    campaign_id: uuid.UUID,
    item_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> Message:
    CampaignDayItemService(session).delete(campaign_id, item_id, current_organization)
    return Message(message="Campaign day item deleted successfully")
