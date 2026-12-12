import uuid
from collections import defaultdict

from sqlmodel import Session, col, select

from app.modules.assets.models import Asset
from app.modules.campaign.models import (
    Campaign,
    CampaignInputAsset,
    CampaignInputVersion,
    CampaignProduct,
)
from app.modules.country.models import Country
from app.modules.language.models import Language
from app.modules.product.models import Product


class CampaignRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_for_organization(
        self, campaign_id: uuid.UUID, organization_id: uuid.UUID
    ) -> Campaign | None:
        statement = select(Campaign).where(
            col(Campaign.id) == campaign_id,
            col(Campaign.organization_id) == organization_id,
        )
        return self.session.exec(statement).first()

    def list_for_organization(
        self, organization_id: uuid.UUID
    ) -> tuple[list[Campaign], int]:
        statement = (
            select(Campaign)
            .where(col(Campaign.organization_id) == organization_id)
            .order_by(col(Campaign.created_at).desc(), col(Campaign.id).desc())
        )
        records = list(self.session.exec(statement).all())
        return records, len(records)

    def get_latest_input_version(
        self, campaign_id: uuid.UUID
    ) -> CampaignInputVersion | None:
        statement = (
            select(CampaignInputVersion)
            .where(col(CampaignInputVersion.campaign_id) == campaign_id)
            .order_by(col(CampaignInputVersion.version).desc())
        )
        return self.session.exec(statement).first()

    def get_latest_input_versions_for_campaigns(
        self, campaign_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, CampaignInputVersion]:
        if not campaign_ids:
            return {}
        statement = (
            select(CampaignInputVersion)
            .where(col(CampaignInputVersion.campaign_id).in_(campaign_ids))
            .order_by(
                col(CampaignInputVersion.campaign_id),
                col(CampaignInputVersion.version).desc(),
            )
        )
        latest_by_campaign: dict[uuid.UUID, CampaignInputVersion] = {}
        for row in self.session.exec(statement).all():
            if row.campaign_id not in latest_by_campaign:
                latest_by_campaign[row.campaign_id] = row
        return latest_by_campaign

    def get_asset_ids(self, input_version_id: uuid.UUID) -> list[uuid.UUID]:
        statement = (
            select(CampaignInputAsset.asset_id)
            .where(
                col(CampaignInputAsset.campaign_input_version_id) == input_version_id
            )
            .order_by(col(CampaignInputAsset.asset_id))
        )
        return list(self.session.exec(statement).all())

    def get_asset_ids_for_versions(
        self, input_version_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[uuid.UUID]]:
        if not input_version_ids:
            return {}
        statement = (
            select(CampaignInputAsset)
            .where(
                col(CampaignInputAsset.campaign_input_version_id).in_(input_version_ids)
            )
            .order_by(col(CampaignInputAsset.asset_id))
        )
        grouped: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
        for row in self.session.exec(statement).all():
            grouped[row.campaign_input_version_id].append(row.asset_id)
        return dict(grouped)

    def add_input_assets(
        self, input_version_id: uuid.UUID, asset_ids: list[uuid.UUID]
    ) -> None:
        links = [
            CampaignInputAsset(
                campaign_input_version_id=input_version_id,
                asset_id=asset_id,
            )
            for asset_id in asset_ids
        ]
        self.session.add_all(links)

    def count_products_for_organization(
        self, product_ids: list[uuid.UUID], organization_id: uuid.UUID
    ) -> int:
        if not product_ids:
            return 0
        statement = select(Product.id).where(
            col(Product.id).in_(product_ids),
            col(Product.organization_id) == organization_id,
        )
        return len(self.session.exec(statement).all())

    def add_campaign_products(
        self, campaign_id: uuid.UUID, product_ids: list[uuid.UUID]
    ) -> None:
        self.session.add_all(
            [
                CampaignProduct(campaign_id=campaign_id, product_id=product_id)
                for product_id in product_ids
            ]
        )

    def replace_campaign_products(
        self, campaign_id: uuid.UUID, product_ids: list[uuid.UUID]
    ) -> None:
        existing = self.session.exec(
            select(CampaignProduct).where(
                col(CampaignProduct.campaign_id) == campaign_id
            )
        ).all()
        for row in existing:
            self.session.delete(row)
        self.add_campaign_products(campaign_id, product_ids)

    def get_product_ids(self, campaign_id: uuid.UUID) -> list[uuid.UUID]:
        statement = (
            select(CampaignProduct.product_id)
            .where(col(CampaignProduct.campaign_id) == campaign_id)
            .order_by(col(CampaignProduct.product_id))
        )
        return list(self.session.exec(statement).all())

    def get_product_ids_for_campaigns(
        self, campaign_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[uuid.UUID]]:
        if not campaign_ids:
            return {}
        statement = (
            select(CampaignProduct)
            .where(col(CampaignProduct.campaign_id).in_(campaign_ids))
            .order_by(
                col(CampaignProduct.campaign_id),
                col(CampaignProduct.product_id),
            )
        )
        grouped: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
        for row in self.session.exec(statement).all():
            grouped[row.campaign_id].append(row.product_id)
        return dict(grouped)

    def count_assets_for_organization(
        self, asset_ids: list[uuid.UUID], organization_id: uuid.UUID
    ) -> int:
        if not asset_ids:
            return 0
        statement = select(Asset.id).where(
            col(Asset.id).in_(asset_ids),
            col(Asset.organization_id) == organization_id,
        )
        return len(self.session.exec(statement).all())

    def country_exists(self, alpha2_code: str) -> bool:
        return self.session.get(Country, alpha2_code) is not None

    def language_exists(self, glottocode: str) -> bool:
        return self.session.get(Language, glottocode) is not None

    def delete(self, campaign: Campaign) -> None:
        self.session.delete(campaign)
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
