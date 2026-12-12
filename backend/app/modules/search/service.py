import logging
import threading
import uuid

from sqlmodel import Session

from app.core.exceptions import AppError
from app.infrastructure.search.client import SearchUnavailableError
from app.infrastructure.search.indexer import (
    CAMPAIGNS_INDEX,
    PRODUCTS_INDEX,
    ensure_indexes,
    replace_organization_documents,
)
from app.modules.campaign.schemas import CampaignPublic
from app.modules.campaign.service import CampaignService
from app.modules.organization.models import Organization
from app.modules.product.schemas import ProductPublic
from app.modules.product.service import ProductService
from app.modules.search.schemas import SearchResultsPublic

logger = logging.getLogger(__name__)

# Organizations whose existing rows were backfilled into Meilisearch by this process.
_synced_organizations: set[uuid.UUID] = set()
_sync_lock = threading.Lock()


class SearchService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.products = ProductService(session)
        self.campaigns = CampaignService(session)

    def search(
        self, query: str, organization: Organization, limit: int
    ) -> SearchResultsPublic:
        query = query.strip()
        if not query:
            return SearchResultsPublic(query=query)
        try:
            client = ensure_indexes()
            self._backfill_once(organization)
            organization_id = str(organization.id)
            product_ids = client.search_ids(
                PRODUCTS_INDEX, query, organization_id=organization_id, limit=limit
            )
            campaign_ids = client.search_ids(
                CAMPAIGNS_INDEX, query, organization_id=organization_id, limit=limit
            )
        except SearchUnavailableError:
            logger.warning("Search unavailable", exc_info=True)
            raise AppError(
                503, "search_unavailable", "Search is temporarily unavailable."
            ) from None

        return SearchResultsPublic(
            query=query,
            products=self._load_products(product_ids, organization),
            campaigns=self._load_campaigns(campaign_ids, organization),
        )

    def reindex(self, organization: Organization) -> None:
        """Rebuild this organization's documents from the database."""
        products, _ = self.products.list_all(organization)
        campaigns, _ = self.campaigns.list_all(organization)
        try:
            replace_organization_documents(organization.id, products, campaigns)
        except SearchUnavailableError:
            logger.warning("Search reindex failed", exc_info=True)
            raise AppError(
                503, "search_unavailable", "Search is temporarily unavailable."
            ) from None
        _synced_organizations.add(organization.id)

    def _backfill_once(self, organization: Organization) -> None:
        # Rows created before Meilisearch was wired in are not indexed yet.
        if organization.id in _synced_organizations:
            return
        with _sync_lock:
            if organization.id not in _synced_organizations:
                self.reindex(organization)

    def _load_products(
        self, ids: list[str], organization: Organization
    ) -> list[ProductPublic]:
        # DB is the source of truth: hits are re-checked against the organization
        # and stale documents (deleted rows) drop out. Meilisearch order is kept.
        found: list[ProductPublic] = []
        for raw_id in ids:
            try:
                found.append(self.products.get(uuid.UUID(raw_id), organization))
            except AppError:
                continue
        return found

    def _load_campaigns(
        self, ids: list[str], organization: Organization
    ) -> list[CampaignPublic]:
        found: list[CampaignPublic] = []
        for raw_id in ids:
            try:
                found.append(self.campaigns.get(uuid.UUID(raw_id), organization))
            except AppError:
                continue
        return found
