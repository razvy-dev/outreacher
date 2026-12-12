import uuid

from sqlmodel import Session, col, select

from app.modules.assets.models import Asset
from app.modules.organization.models import Organization


class AssetRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def save(self, asset: Asset) -> Asset:
        self.session.add(asset)
        self.session.commit()
        self.session.refresh(asset)
        return asset

    def get_for_user(self, asset_id: uuid.UUID, user_id: uuid.UUID) -> Asset | None:
        statement = (
            select(Asset)
            .join(Organization, col(Organization.id) == col(Asset.organization_id))
            .where(col(Asset.id) == asset_id, col(Organization.user_id) == user_id)
        )
        return self.session.exec(statement).first()

    def get(self, asset_id: uuid.UUID) -> Asset | None:
        return self.session.get(Asset, asset_id)

    def rollback(self) -> None:
        self.session.rollback()
