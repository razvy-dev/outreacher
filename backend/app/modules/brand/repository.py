import uuid

from sqlmodel import Session, col, select

from app.modules.brand.models import Brand
from app.modules.assets.models import Asset


class BrandRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def save(self, brand: Brand) -> Brand:
        self.session.add(brand)
        self.session.commit()
        self.session.refresh(brand)
        return brand

    def exists_for_organization(self, organization_id: uuid.UUID) -> bool:
        return self.session.exec(
            select(Brand.id).where(col(Brand.organization_id) == organization_id)
        ).first() is not None

    def asset_belongs_to_organization(
        self, asset_id: uuid.UUID, organization_id: uuid.UUID
    ) -> bool:
        asset = self.session.get(Asset, asset_id)
        return asset is not None and asset.organization_id == organization_id

    def rollback(self) -> None:
        self.session.rollback()
