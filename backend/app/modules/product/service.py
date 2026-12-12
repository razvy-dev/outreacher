import uuid
from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.exceptions import AppError
from app.infrastructure.search import indexer
from app.modules.organization.models import Organization
from app.modules.product.models import Product, ProductPriceTier
from app.modules.product.repository import ProductRepository
from app.modules.product.schemas import (
    ProductCreate,
    ProductPriceTierCreate,
    ProductPriceTierPublic,
    ProductPublic,
    ProductUpdate,
)

NULLABLE_UPDATE_FIELDS = frozenset(
    {
        "event_start",
        "event_end",
        "venue",
        "venue_address",
    }
)


class ProductService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = ProductRepository(session)

    def create(self, data: ProductCreate, organization: Organization) -> ProductPublic:
        name = self._clean_required_text(
            data.name,
            code="invalid_product_name",
            message="Product name must contain a non-whitespace character.",
        )
        description = self._clean_required_text(
            data.description,
            code="invalid_product_description",
            message="Product description must contain a non-whitespace character.",
        )
        venue = self._clean_optional_text(data.venue)
        venue_address = self._clean_optional_text(data.venue_address)
        self._validate_event_dates(data.event_start, data.event_end)

        product = Product(
            organization_id=organization.id,
            name=name,
            description=description,
            price=data.price,
            event_start=data.event_start,
            event_end=data.event_end,
            venue=venue,
            venue_address=venue_address,
        )
        try:
            self.session.add(product)
            self.session.flush()
            if data.price_tiers:
                tier_models = self._build_tier_models(product.id, data.price_tiers)
                self.repository.replace_price_tiers(product.id, tier_models)
            self.session.commit()
            self.session.refresh(product)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "product_conflict",
                "Could not save product due to a database constraint conflict.",
            ) from None

        tiers = self.repository.get_price_tiers(product.id)
        public = self._to_public(product, tiers)
        indexer.index_product(public)
        return public

    def list_all(self, organization: Organization) -> tuple[list[ProductPublic], int]:
        products, count = self.repository.list_for_organization(organization.id)
        tiers_by_product = self.repository.get_price_tiers_for_products(
            [product.id for product in products]
        )
        return [
            self._to_public(product, tiers_by_product.get(product.id, []))
            for product in products
        ], count

    def get(self, product_id: uuid.UUID, organization: Organization) -> ProductPublic:
        product = self._get_record(product_id, organization)
        tiers = self.repository.get_price_tiers(product.id)
        return self._to_public(product, tiers)

    def update(
        self,
        product_id: uuid.UUID,
        data: ProductUpdate,
        organization: Organization,
    ) -> ProductPublic:
        product = self._get_record(product_id, organization)
        values = data.model_dump(exclude_unset=True)
        if not values:
            raise AppError(
                422,
                "empty_product_update",
                "Provide at least one product field to update.",
            )

        has_tiers = "price_tiers" in values
        values.pop("price_tiers", None)
        if has_tiers and data.price_tiers is None:
            raise AppError(
                422,
                "null_product_field",
                "Product price_tiers cannot be set to null.",
            )

        if any(
            value is None and key not in NULLABLE_UPDATE_FIELDS
            for key, value in values.items()
        ):
            raise AppError(
                422,
                "null_product_field",
                "Required product fields cannot be set to null.",
            )

        if "name" in values:
            values["name"] = self._clean_required_text(
                str(values["name"]),
                code="invalid_product_name",
                message="Product name must contain a non-whitespace character.",
            )
        if "description" in values:
            values["description"] = self._clean_required_text(
                str(values["description"]),
                code="invalid_product_description",
                message="Product description must contain a non-whitespace character.",
            )
        if "venue" in values:
            values["venue"] = self._clean_optional_text(values["venue"])
        if "venue_address" in values:
            values["venue_address"] = self._clean_optional_text(values["venue_address"])

        event_start: date | None = values.get("event_start", product.event_start)
        event_end: date | None = values.get("event_end", product.event_end)
        self._validate_event_dates(event_start, event_end)

        product.sqlmodel_update(values)
        try:
            if has_tiers and data.price_tiers is not None:
                tier_models = self._build_tier_models(product.id, data.price_tiers)
                self.repository.replace_price_tiers(product.id, tier_models)
            self.session.add(product)
            self.session.commit()
            self.session.refresh(product)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "product_conflict",
                "Could not update product due to a database constraint conflict.",
            ) from None

        tiers = self.repository.get_price_tiers(product.id)
        public = self._to_public(product, tiers)
        indexer.index_product(public)
        return public

    def delete(self, product_id: uuid.UUID, organization: Organization) -> None:
        product = self._get_record(product_id, organization)
        self.repository.delete(product)
        indexer.remove_product(product_id)

    def _get_record(self, product_id: uuid.UUID, organization: Organization) -> Product:
        product = self.repository.get_for_organization(product_id, organization.id)
        if product is None:
            raise AppError(404, "product_not_found", "Product not found.")
        return product

    @staticmethod
    def _clean_required_text(value: str, *, code: str, message: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise AppError(422, code, message)
        return cleaned

    @staticmethod
    def _clean_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @staticmethod
    def _validate_event_dates(event_start: date | None, event_end: date | None) -> None:
        if (
            event_start is not None
            and event_end is not None
            and event_start > event_end
        ):
            raise AppError(
                422,
                "invalid_product_event_dates",
                "event_start cannot be after event_end.",
            )

    @staticmethod
    def _build_tier_models(
        product_id: uuid.UUID, tiers: list[ProductPriceTierCreate]
    ) -> list[ProductPriceTier]:
        return [
            ProductPriceTier(
                product_id=product_id,
                start_date=tier.start_date,
                end_date=tier.end_date,
                price=tier.price,
            )
            for tier in tiers
        ]

    @staticmethod
    def _to_public(product: Product, tiers: list[ProductPriceTier]) -> ProductPublic:
        return ProductPublic(
            id=product.id,
            organization_id=product.organization_id,
            name=product.name,
            description=product.description,
            price=product.price,
            event_start=product.event_start,
            event_end=product.event_end,
            venue=product.venue,
            venue_address=product.venue_address,
            price_tiers=[
                ProductPriceTierPublic.model_validate(tier, from_attributes=True)
                for tier in tiers
            ],
        )
