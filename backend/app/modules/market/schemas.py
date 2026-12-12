import uuid

from sqlmodel import SQLModel

from app.modules.market.models import Market


class MarketPublic(SQLModel):
    id: uuid.UUID
    taxonomy: str
    taxonomy_version: str
    source_code: str
    name: str
    parent_id: uuid.UUID | None
    level: int
    source_url: str


class MarketsPublic(SQLModel):
    data: list[MarketPublic]
    count: int


def market_to_public(market: Market) -> MarketPublic:
    return MarketPublic.model_validate(market)
