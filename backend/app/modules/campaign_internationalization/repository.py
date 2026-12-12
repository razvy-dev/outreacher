import uuid
from datetime import UTC, datetime

from sqlmodel import Session, col, select

from app.modules.campaign.models import Campaign, CampaignProduct
from app.modules.campaign_internationalization.models import (
    CampaignCountryGeneration,
    CampaignCountryGenerationStatus,
    CampaignShortGeneration,
    CampaignTargetCountry,
)
from app.modules.country.models import Country
from app.modules.short.models import Short


class CampaignInternationalizationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_source_campaign(
        self, campaign_id: uuid.UUID, organization_id: uuid.UUID
    ) -> Campaign | None:
        statement = select(Campaign).where(
            col(Campaign.id) == campaign_id,
            col(Campaign.organization_id) == organization_id,
        )
        return self.session.exec(statement).first()

    def count_countries(self, country_codes: list[str]) -> int:
        statement = select(Country.alpha2_code).where(
            col(Country.alpha2_code).in_(country_codes)
        )
        return len(self.session.exec(statement).all())

    def add_target_countries(
        self, campaign_id: uuid.UUID, country_codes: list[str]
    ) -> None:
        self.session.add_all(
            [
                CampaignTargetCountry(campaign_id=campaign_id, country_code=code)
                for code in country_codes
            ]
        )

    def copy_campaign_products(
        self, source_campaign_id: uuid.UUID, campaign_id: uuid.UUID
    ) -> None:
        source_links = self.session.exec(
            select(CampaignProduct).where(
                col(CampaignProduct.campaign_id) == source_campaign_id
            )
        ).all()
        self.session.add_all(
            [
                CampaignProduct(campaign_id=campaign_id, product_id=link.product_id)
                for link in source_links
            ]
        )

    def get_target_country_codes(self, campaign_id: uuid.UUID) -> list[str]:
        statement = (
            select(CampaignTargetCountry.country_code)
            .where(col(CampaignTargetCountry.campaign_id) == campaign_id)
            .order_by(col(CampaignTargetCountry.country_code))
        )
        return list(self.session.exec(statement).all())

    def get_target_country_codes_for_campaigns(
        self, campaign_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[str]]:
        if not campaign_ids:
            return {}
        statement = (
            select(CampaignTargetCountry)
            .where(col(CampaignTargetCountry.campaign_id).in_(campaign_ids))
            .order_by(
                col(CampaignTargetCountry.campaign_id),
                col(CampaignTargetCountry.country_code),
            )
        )
        result: dict[uuid.UUID, list[str]] = {}
        for link in self.session.exec(statement).all():
            result.setdefault(link.campaign_id, []).append(link.country_code)
        return result

    def get_generation(
        self, campaign_id: uuid.UUID, country_code: str
    ) -> CampaignCountryGeneration | None:
        statement = select(CampaignCountryGeneration).where(
            col(CampaignCountryGeneration.campaign_id) == campaign_id,
            col(CampaignCountryGeneration.country_code) == country_code,
        )
        return self.session.exec(statement).first()

    def list_generations(
        self, campaign_id: uuid.UUID
    ) -> list[CampaignCountryGeneration]:
        statement = (
            select(CampaignCountryGeneration)
            .where(col(CampaignCountryGeneration.campaign_id) == campaign_id)
            .order_by(col(CampaignCountryGeneration.country_code))
        )
        return list(self.session.exec(statement).all())

    def list_short_generations(
        self, campaign_id: uuid.UUID, country_code: str
    ) -> list[tuple[CampaignShortGeneration, Short]]:
        statement = (
            select(CampaignShortGeneration, Short)
            .join(Short, col(Short.id) == col(CampaignShortGeneration.source_short_id))
            .where(
                col(CampaignShortGeneration.campaign_id) == campaign_id,
                col(CampaignShortGeneration.country_code) == country_code,
            )
            .order_by(col(Short.date), col(Short.id))
        )
        return list(self.session.exec(statement).all())

    def ensure_short_generations(
        self,
        campaign_id: uuid.UUID,
        country_code: str,
        source_shorts: list[Short],
    ) -> list[CampaignShortGeneration]:
        existing_items = self.session.exec(
            select(CampaignShortGeneration).where(
                col(CampaignShortGeneration.campaign_id) == campaign_id,
                col(CampaignShortGeneration.country_code) == country_code,
            )
        ).all()
        existing = {item.source_short_id: item for item in existing_items}
        for short in source_shorts:
            if short.id not in existing:
                item = CampaignShortGeneration(
                    campaign_id=campaign_id,
                    country_code=country_code,
                    source_short_id=short.id,
                    status=CampaignCountryGenerationStatus.PENDING,
                )
                self.session.add(item)
                existing[short.id] = item
            elif existing[short.id].status == CampaignCountryGenerationStatus.FAILED:
                existing[short.id].status = CampaignCountryGenerationStatus.PENDING
                existing[short.id].error_message = None
                existing[short.id].updated_at = datetime.now(UTC)
        self.session.commit()
        return [existing[short.id] for short in source_shorts]

    def ensure_generations(
        self, campaign_id: uuid.UUID, country_codes: list[str]
    ) -> list[CampaignCountryGeneration]:
        existing = {
            item.country_code: item for item in self.list_generations(campaign_id)
        }
        for country_code in country_codes:
            if country_code not in existing:
                item = CampaignCountryGeneration(
                    campaign_id=campaign_id,
                    country_code=country_code,
                    status=CampaignCountryGenerationStatus.PENDING,
                )
                self.session.add(item)
                existing[country_code] = item
            elif (
                existing[country_code].status == CampaignCountryGenerationStatus.FAILED
            ):
                existing[country_code].status = CampaignCountryGenerationStatus.PENDING
                existing[country_code].error_message = None
                existing[country_code].updated_at = datetime.now(UTC)
        self.session.commit()
        return [existing[code] for code in country_codes]
