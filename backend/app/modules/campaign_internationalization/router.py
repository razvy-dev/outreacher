import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentOrganization, SessionDep
from app.modules.campaign_internationalization.schemas import (
    CampaignCountryGenerationsPublic,
    CampaignInternationalizationCreate,
    CampaignInternationalizationPublic,
)
from app.modules.campaign_internationalization.service import (
    CampaignInternationalizationService,
)

router = APIRouter(prefix="/campaign-internationalizations", tags=["campaigns"])


@router.post(
    "/",
    response_model=CampaignInternationalizationPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_campaign_internationalization(
    session: SessionDep,
    data: CampaignInternationalizationCreate,
    current_organization: CurrentOrganization,
) -> CampaignInternationalizationPublic:
    return CampaignInternationalizationService(session).create(
        data, current_organization
    )


@router.post(
    "/{campaign_id}/start",
    response_model=CampaignCountryGenerationsPublic,
)
async def start_campaign_internationalization(
    campaign_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> CampaignCountryGenerationsPublic:
    return await CampaignInternationalizationService(session).start_generation(
        campaign_id, current_organization
    )


@router.get(
    "/{campaign_id}/results",
    response_model=CampaignCountryGenerationsPublic,
)
def get_campaign_internationalization_results(
    campaign_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> CampaignCountryGenerationsPublic:
    return CampaignInternationalizationService(session).list_generations(
        campaign_id, current_organization
    )
