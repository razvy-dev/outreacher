import uuid

from sqlmodel import Session, col, select

from app.modules.assets.models import Asset
from app.modules.brand.models import Brand


class BrandRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def save(self, brand: Brand) -> Brand:
        self.session.add(brand)
        self.session.commit()
        self.session.refresh(brand)
        return brand

    def get(self, brand_id: uuid.UUID) -> Brand | None:
        return self.session.get(Brand, brand_id)

    def get_by_organization(self, organization_id: uuid.UUID) -> Brand | None:
        return self.session.exec(
            select(Brand).where(col(Brand.organization_id) == organization_id)
        ).first()

    def exists_for_organization(self, organization_id: uuid.UUID) -> bool:
        return (
            self.session.exec(
                select(Brand.id).where(col(Brand.organization_id) == organization_id)
            ).first()
            is not None
        )

    def get_assets(self, asset_ids: list[uuid.UUID]) -> list[Asset]:
        if not asset_ids:
            return []
        assets = self.session.exec(
            select(Asset).where(col(Asset.id).in_(asset_ids))
        ).all()
        by_id = {asset.id: asset for asset in assets}
        return [by_id[asset_id] for asset_id in asset_ids if asset_id in by_id]

    def asset_belongs_to_organization(
        self, asset_id: uuid.UUID, organization_id: uuid.UUID
    ) -> bool:
        asset = self.session.get(Asset, asset_id)
        return asset is not None and asset.organization_id == organization_id

    def rollback(self) -> None:
        self.session.rollback()
