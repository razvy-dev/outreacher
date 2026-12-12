import uuid

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.campaign.enums import CampaignStatus
from app.modules.campaign.models import Campaign
from app.modules.campaign_internationalization.models import (
    CampaignCountryGenerationStatus,
)
from app.modules.campaign_internationalization.repository import (
    CampaignInternationalizationRepository,
)
from app.modules.campaign_internationalization.schemas import (
    CampaignCountryGenerationPublic,
    CampaignCountryGenerationsPublic,
    CampaignInternationalizationCreate,
    CampaignInternationalizationPublic,
)
from app.modules.organization.models import Organization


class CampaignInternationalizationService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = CampaignInternationalizationRepository(session)

    def create(
        self,
        data: CampaignInternationalizationCreate,
        organization: Organization,
    ) -> CampaignInternationalizationPublic:
        source = self.repository.get_source_campaign(
            data.source_campaign_id, organization.id
        )
        if source is None:
            raise AppError(
                404,
                "source_campaign_not_found",
                "Source campaign not found.",
            )

        country_codes = list(
            dict.fromkeys(code.strip().upper() for code in data.target_country_codes)
        )
        if not country_codes or any(len(code) != 2 for code in country_codes):
            raise AppError(
                422,
                "invalid_target_countries",
                "Select one or more valid two-letter country codes.",
            )
        if self.repository.count_countries(country_codes) != len(country_codes):
            raise AppError(
                422,
                "invalid_target_countries",
                "One or more selected countries do not exist.",
            )

        campaign = Campaign(
            organization_id=organization.id,
            source_campaign_id=source.id,
            name=source.name,
            status=CampaignStatus.WORKING,
        )
        try:
            self.session.add(campaign)
            self.session.flush()
            self.repository.add_target_countries(campaign.id, country_codes)
            self.repository.copy_campaign_products(source.id, campaign.id)
            self.session.commit()
            self.session.refresh(campaign)
        except IntegrityError:
            self.session.rollback()
            raise AppError(
                409,
                "campaign_internationalization_conflict",
                "Could not save campaign internationalization.",
            ) from None

        return CampaignInternationalizationPublic(
            id=campaign.id,
            source_campaign_id=source.id,
            name=campaign.name,
            status=campaign.status,
            target_country_codes=country_codes,
            created_at=campaign.created_at,
            updated_at=campaign.updated_at,
        )

    async def start_generation(
        self, campaign_id: uuid.UUID, organization: Organization
    ) -> CampaignCountryGenerationsPublic:
        campaign = self.repository.get_source_campaign(campaign_id, organization.id)
        if campaign is None or campaign.source_campaign_id is None:
            raise AppError(
                404,
                "campaign_internationalization_not_found",
                "Campaign internationalization not found.",
            )
        country_codes = self.repository.get_target_country_codes(campaign.id)
        if not country_codes:
            raise AppError(
                409,
                "campaign_target_countries_missing",
                "This campaign has no target countries.",
            )

        generations = self.repository.ensure_generations(campaign.id, country_codes)
        from app.infrastructure.tasks.campaign_internationalization import (
            enqueue_country_generation,
        )

        try:
            for generation in generations:
                if generation.status == CampaignCountryGenerationStatus.READY:
                    continue
                await enqueue_country_generation(
                    campaign_id=str(campaign.id),
                    country_code=generation.country_code,
                )
        except Exception as exc:
            raise AppError(
                503,
                "campaign_generation_enqueue_failed",
                "The campaign was saved, but its generation job could not be queued.",
            ) from exc

        refreshed = self.repository.list_generations(campaign.id)
        return CampaignCountryGenerationsPublic(
            data=[
                CampaignCountryGenerationPublic.model_validate(item)
                for item in refreshed
            ],
            count=len(refreshed),
        )

    def list_generations(
        self, campaign_id: uuid.UUID, organization: Organization
    ) -> CampaignCountryGenerationsPublic:
        campaign = self.repository.get_source_campaign(campaign_id, organization.id)
        if campaign is None or campaign.source_campaign_id is None:
            raise AppError(
                404,
                "campaign_internationalization_not_found",
                "Campaign internationalization not found.",
            )
        generations = self.repository.list_generations(campaign.id)
        return CampaignCountryGenerationsPublic(
            data=[
                CampaignCountryGenerationPublic.model_validate(item)
                for item in generations
            ],
            count=len(generations),
        )
