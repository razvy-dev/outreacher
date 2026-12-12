import uuid

from sqlmodel import Session, col, select

from app.modules.assets.models import Asset
from app.modules.campaign.models import Campaign
from app.modules.short.models import Short


class ShortRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def save(self, short: Short) -> Short:
        self.session.add(short)
        self.session.commit()
        self.session.refresh(short)
        return short

    def get_for_organization(
        self, short_id: uuid.UUID, organization_id: uuid.UUID
    ) -> tuple[Short, Asset] | None:
        statement = (
            select(Short, Asset)
            .join(Campaign, col(Campaign.id) == col(Short.campaign_id))
            .join(Asset, col(Asset.id) == col(Short.asset_id))
            .where(
                col(Short.id) == short_id,
                col(Campaign.organization_id) == organization_id,
            )
        )
        row = self.session.exec(statement).first()
        return (row[0], row[1]) if row else None

    def list_for_organization(
        self,
        organization_id: uuid.UUID,
        campaign_id: uuid.UUID | None = None,
    ) -> list[tuple[Short, Asset]]:
        statement = (
            select(Short, Asset)
            .join(Campaign, col(Campaign.id) == col(Short.campaign_id))
            .join(Asset, col(Asset.id) == col(Short.asset_id))
            .where(col(Campaign.organization_id) == organization_id)
            .order_by(col(Short.date).desc(), col(Short.id).desc())
        )
        if campaign_id is not None:
            statement = statement.where(col(Short.campaign_id) == campaign_id)
        return [(short, asset) for short, asset in self.session.exec(statement).all()]

    def delete_asset(self, asset: Asset) -> None:
        # The short row is removed by the asset_id ON DELETE CASCADE constraint.
        self.session.delete(asset)
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
