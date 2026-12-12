import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentOrganization, CurrentUser, SessionDep
from app.modules.campaign_internationalization.schemas import (
    CampaignCountryGenerationsPublic,
    CampaignInternationalizationCreate,
    CampaignInternationalizationPublic,
    GuardrailReviewRequest,
)
from app.modules.campaign_internationalization.service import (
    CampaignInternationalizationService,
)
from app.modules.cultural_guardrails.schemas import GuardrailReviewDecision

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


@router.post(
    "/{campaign_id}/countries/{country_code}/guardrails/review",
    response_model=GuardrailReviewDecision,
)
def review_country_guardrails(
    campaign_id: uuid.UUID,
    country_code: str,
    data: GuardrailReviewRequest,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> GuardrailReviewDecision:
    return CampaignInternationalizationService(session).review_guardrails(
        campaign_id=campaign_id,
        country_code=country_code,
        data=data,
        organization=current_organization,
        user=current_user,
    )
