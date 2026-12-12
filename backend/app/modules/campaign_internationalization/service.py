import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.campaign.enums import CampaignStatus
from app.modules.campaign.models import Campaign
from app.modules.campaign_internationalization.models import (
    CampaignCountryGeneration,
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
    CampaignShortGenerationPublic,
)
from app.modules.organization.models import Organization

logger = logging.getLogger(__name__)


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
            start_date=source.start_date,
            end_date=source.end_date,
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

        for generation in generations:
            if generation.status == CampaignCountryGenerationStatus.READY:
                continue
            try:
                await enqueue_country_generation(
                    campaign_id=str(campaign.id),
                    country_code=generation.country_code,
                )
            except Exception:
                generation.status = CampaignCountryGenerationStatus.FAILED
                generation.error_message = "generation_enqueue_failed"
                generation.updated_at = datetime.now(UTC)
                self.session.add(generation)
                self.session.commit()
                logger.warning(
                    "Campaign country outbox insert failed campaign=%s country=%s",
                    campaign.id,
                    generation.country_code,
                    exc_info=False,
                )

        refreshed = self.repository.list_generations(campaign.id)
        return self._generations_public(campaign.id, refreshed)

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
        return self._generations_public(campaign.id, generations)

    def _generations_public(
        self,
        campaign_id: uuid.UUID,
        generations: list[CampaignCountryGeneration],
    ) -> CampaignCountryGenerationsPublic:
        data: list[CampaignCountryGenerationPublic] = []
        for item in generations:
            shorts = self.repository.list_short_generations(
                campaign_id, item.country_code
            )
            data.append(
                CampaignCountryGenerationPublic(
                    **item.model_dump(),
                    shorts=[
                        CampaignShortGenerationPublic(
                            **generation.model_dump(),
                            source_name=source.name,
                            source_date=source.date,
                        )
                        for generation, source in shorts
                    ],
                )
            )
        return CampaignCountryGenerationsPublic(data=data, count=len(data))
