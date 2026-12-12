import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentOrganization, SessionDep
from app.core.schemas import Message
from app.modules.product.schemas import (
    ProductCreate,
    ProductPublic,
    ProductsPublic,
    ProductUpdate,
)
from app.modules.product.service import ProductService

router = APIRouter(prefix="/products", tags=["products"])


@router.get("/", response_model=ProductsPublic)
def list_products(
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> ProductsPublic:
    records, count = ProductService(session).list_all(current_organization)
    return ProductsPublic(data=records, count=count)


@router.post("/", response_model=ProductPublic, status_code=status.HTTP_201_CREATED)
def create_product(
    session: SessionDep,
    data: ProductCreate,
    current_organization: CurrentOrganization,
) -> ProductPublic:
    return ProductService(session).create(data, current_organization)


@router.get("/{product_id}", response_model=ProductPublic)
def get_product(
    product_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> ProductPublic:
    return ProductService(session).get(product_id, current_organization)


@router.patch("/{product_id}", response_model=ProductPublic)
def update_product(
    product_id: uuid.UUID,
    session: SessionDep,
    data: ProductUpdate,
    current_organization: CurrentOrganization,
) -> ProductPublic:
    return ProductService(session).update(product_id, data, current_organization)


@router.delete("/{product_id}", response_model=Message)
def delete_product(
    product_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> Message:
    ProductService(session).delete(product_id, current_organization)
    return Message(message="Product deleted successfully")
