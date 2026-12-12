import logging
import threading
import uuid
from collections.abc import Callable
from typing import Any

from app.infrastructure.search.client import (
    MeilisearchClient,
    SearchUnavailableError,
    get_search_client,
)
from app.modules.campaign.schemas import CampaignPublic
from app.modules.product.schemas import ProductPublic

logger = logging.getLogger(__name__)

PRODUCTS_INDEX = "products"
CAMPAIGNS_INDEX = "campaigns"

_indexes_ready = False
_indexes_lock = threading.Lock()


def product_document(product: ProductPublic) -> dict[str, Any]:
    return {
        "id": str(product.id),
        "organization_id": str(product.organization_id),
        "name": product.name,
        "description": product.description,
        "venue": product.venue,
        "venue_address": product.venue_address,
    }


def campaign_document(campaign: CampaignPublic) -> dict[str, Any]:
    current = campaign.current_input
    return {
        "id": str(campaign.id),
        "organization_id": str(campaign.organization_id),
        "name": campaign.name,
        "original_text": current.original_text if current else None,
        "objective": current.objective.value if current else None,
    }


def ensure_indexes(client: MeilisearchClient | None = None) -> MeilisearchClient:
    """Create indexes and settings once per process; raises if unreachable."""
    global _indexes_ready
    client = client or get_search_client()
    if _indexes_ready:
        return client
    with _indexes_lock:
        if not _indexes_ready:
            client.ensure_index(
                PRODUCTS_INDEX,
                searchable=["name", "description", "venue", "venue_address"],
            )
            client.ensure_index(CAMPAIGNS_INDEX, searchable=["name", "original_text"])
            _indexes_ready = True
    return client


def replace_organization_documents(
    organization_id: uuid.UUID,
    products: list[ProductPublic],
    campaigns: list[CampaignPublic],
) -> None:
    """Full, idempotent rebuild of one organization's documents."""
    client = ensure_indexes()
    org_filter = f'organization_id = "{organization_id}"'
    client.delete_by_filter(PRODUCTS_INDEX, org_filter)
    client.delete_by_filter(CAMPAIGNS_INDEX, org_filter)
    if products:
        client.replace_documents(
            PRODUCTS_INDEX, [product_document(p) for p in products], wait=True
        )
    if campaigns:
        client.replace_documents(
            CAMPAIGNS_INDEX, [campaign_document(c) for c in campaigns], wait=True
        )


def _best_effort(action: str, operation: Callable[[MeilisearchClient], None]) -> None:
    """Search is a derived view: never let it break a committed DB write."""
    try:
        operation(ensure_indexes())
    except SearchUnavailableError:
        logger.warning("Search index %s failed", action, exc_info=True)


def index_product(product: ProductPublic) -> None:
    _best_effort(
        "product upsert",
        lambda client: client.replace_documents(
            PRODUCTS_INDEX, [product_document(product)]
        ),
    )


def remove_product(product_id: uuid.UUID) -> None:
    _best_effort(
        "product delete",
        lambda client: client.delete_document(PRODUCTS_INDEX, str(product_id)),
    )


def index_campaign(campaign: CampaignPublic) -> None:
    _best_effort(
        "campaign upsert",
        lambda client: client.replace_documents(
            CAMPAIGNS_INDEX, [campaign_document(campaign)]
        ),
    )


def remove_campaign(campaign_id: uuid.UUID) -> None:
    _best_effort(
        "campaign delete",
        lambda client: client.delete_document(CAMPAIGNS_INDEX, str(campaign_id)),
    )
