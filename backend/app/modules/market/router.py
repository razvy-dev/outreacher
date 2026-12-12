import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.modules.market.schemas import MarketsPublic, market_to_public
from app.modules.market.service import MarketService

router = APIRouter(prefix="/markets", tags=["markets"])


@router.get("/", response_model=MarketsPublic)
def read_markets(
    session: SessionDep,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    taxonomy: Annotated[str | None, Query(max_length=32)] = None,
) -> MarketsPublic:
    markets, count = MarketService(session).list_markets(
        skip=skip, limit=limit, taxonomy=taxonomy
    )
    return MarketsPublic(data=[market_to_public(item) for item in markets], count=count)


@router.get("/search", response_model=MarketsPublic)
def search_markets(
    session: SessionDep,
    q: Annotated[str, Query(min_length=1, max_length=255, pattern=r".*\S.*")],
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    taxonomy: Annotated[str | None, Query(max_length=32)] = None,
) -> MarketsPublic:
    markets, count = MarketService(session).search_markets(
        query=q, skip=skip, limit=limit, taxonomy=taxonomy
    )
    return MarketsPublic(data=[market_to_public(item) for item in markets], count=count)


@router.get("/lookup", response_model=MarketsPublic)
def lookup_markets(
    session: SessionDep,
    ids: Annotated[list[uuid.UUID], Query(max_length=200)],
) -> MarketsPublic:
    """Markets for the given ids; unknown ids are skipped."""
    markets = MarketService(session).lookup(ids)
    return MarketsPublic(
        data=[market_to_public(market) for market in markets],
        count=len(markets),
    )
