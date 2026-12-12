import uuid

from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.market.models import Market
from app.modules.market.repository import MarketRepository


class MarketService:
    def __init__(self, session: Session) -> None:
        self.repository = MarketRepository(session)

    def list_markets(
        self, *, skip: int, limit: int, taxonomy: str | None
    ) -> tuple[list[Market], int]:
        return self.repository.list_markets(skip=skip, limit=limit, taxonomy=taxonomy)

    def search_markets(
        self,
        *,
        query: str,
        skip: int,
        limit: int,
        taxonomy: str | None,
    ) -> tuple[list[Market], int]:
        return self.repository.search_markets(
            query=query.strip(), skip=skip, limit=limit, taxonomy=taxonomy
        )

    def require_ids(self, market_ids: list[uuid.UUID]) -> None:
        existing_ids = {market.id for market in self.repository.get_by_ids(market_ids)}
        if existing_ids != set(market_ids):
            raise AppError(
                422, "invalid_market", "One or more selected markets do not exist."
            )

    def lookup(self, market_ids: list[uuid.UUID]) -> list[Market]:
        records = {
            market.id: market for market in self.repository.get_by_ids(market_ids)
        }
        return [records[item] for item in dict.fromkeys(market_ids) if item in records]
