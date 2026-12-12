import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentOrganization, SessionDep
from app.core.schemas import Message
from app.modules.campaign.schemas import (
    CampaignCreate,
    CampaignPublic,
    CampaignsPublic,
    CampaignUpdate,
)
from app.modules.campaign.service import CampaignService

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get("/", response_model=CampaignsPublic)
def list_campaigns(
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> CampaignsPublic:
    records, count = CampaignService(session).list_all(current_organization)
    return CampaignsPublic(data=records, count=count)


@router.post("/", response_model=CampaignPublic, status_code=status.HTTP_201_CREATED)
def create_campaign(
    session: SessionDep,
    data: CampaignCreate,
    current_organization: CurrentOrganization,
) -> CampaignPublic:
    return CampaignService(session).create(data, current_organization)


@router.get("/{campaign_id}", response_model=CampaignPublic)
def get_campaign(
    campaign_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> CampaignPublic:
    return CampaignService(session).get(campaign_id, current_organization)


@router.patch("/{campaign_id}", response_model=CampaignPublic)
def update_campaign(
    campaign_id: uuid.UUID,
    session: SessionDep,
    data: CampaignUpdate,
    current_organization: CurrentOrganization,
) -> CampaignPublic:
    return CampaignService(session).update(campaign_id, data, current_organization)


@router.delete("/{campaign_id}", response_model=Message)
def delete_campaign(
    campaign_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> Message:
    CampaignService(session).delete(campaign_id, current_organization)
    return Message(message="Campaign deleted successfully")
