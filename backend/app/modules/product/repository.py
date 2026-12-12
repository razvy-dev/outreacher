import uuid
from collections import defaultdict

from sqlmodel import Session, col, select

from app.modules.product.models import Product, ProductPriceTier


class ProductRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_for_organization(
        self, product_id: uuid.UUID, organization_id: uuid.UUID
    ) -> Product | None:
        statement = select(Product).where(
            col(Product.id) == product_id,
            col(Product.organization_id) == organization_id,
        )
        return self.session.exec(statement).first()

    def list_for_organization(
        self, organization_id: uuid.UUID
    ) -> tuple[list[Product], int]:
        statement = (
            select(Product)
            .where(col(Product.organization_id) == organization_id)
            .order_by(col(Product.name), col(Product.id))
        )
        records = list(self.session.exec(statement).all())
        return records, len(records)

    def get_price_tiers(self, product_id: uuid.UUID) -> list[ProductPriceTier]:
        statement = (
            select(ProductPriceTier)
            .where(col(ProductPriceTier.product_id) == product_id)
            .order_by(
                col(ProductPriceTier.start_date),
                col(ProductPriceTier.end_date),
                col(ProductPriceTier.id),
            )
        )
        return list(self.session.exec(statement).all())

    def get_price_tiers_for_products(
        self, product_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[ProductPriceTier]]:
        if not product_ids:
            return {}
        statement = (
            select(ProductPriceTier)
            .where(col(ProductPriceTier.product_id).in_(product_ids))
            .order_by(
                col(ProductPriceTier.start_date),
                col(ProductPriceTier.end_date),
                col(ProductPriceTier.id),
            )
        )
        grouped: dict[uuid.UUID, list[ProductPriceTier]] = defaultdict(list)
        for tier in self.session.exec(statement).all():
            grouped[tier.product_id].append(tier)
        return dict(grouped)

    def replace_price_tiers(
        self, product_id: uuid.UUID, tiers: list[ProductPriceTier]
    ) -> None:
        existing = self.session.exec(
            select(ProductPriceTier).where(
                col(ProductPriceTier.product_id) == product_id
            )
        ).all()
        for row in existing:
            self.session.delete(row)
        self.session.add_all(tiers)

    def save(self, product: Product) -> Product:
        self.session.add(product)
        self.session.commit()
        self.session.refresh(product)
        return product

    def delete(self, product: Product) -> None:
        existing_tiers = self.session.exec(
            select(ProductPriceTier).where(
                col(ProductPriceTier.product_id) == product.id
            )
        ).all()
        for row in existing_tiers:
            self.session.delete(row)
        self.session.delete(product)
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
