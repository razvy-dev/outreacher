from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.modules.industry.schemas import (
    IndustriesPublic,
    industry_to_public,
)
from app.modules.industry.service import IndustryService

router = APIRouter(prefix="/industries", tags=["industries"])


@router.get("/", response_model=IndustriesPublic)
def read_industries(
    session: SessionDep,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> IndustriesPublic:
    industries, count = IndustryService(session).list_industries(skip=skip, limit=limit)
    return IndustriesPublic(
        data=[industry_to_public(industry) for industry in industries],
        count=count,
    )


@router.get("/search", response_model=IndustriesPublic)
def search_industries(
    session: SessionDep,
    q: Annotated[str, Query(min_length=1, max_length=255, pattern=r".*\S.*")],
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> IndustriesPublic:
    industries, count = IndustryService(session).search_industries(
        query=q, skip=skip, limit=limit
    )
    return IndustriesPublic(
        data=[industry_to_public(industry) for industry in industries],
        count=count,
    )


@router.get("/lookup", response_model=IndustriesPublic)
def lookup_industries(
    session: SessionDep,
    codes: Annotated[list[str], Query(max_length=200)],
) -> IndustriesPublic:
    """Industries for the given codes, in request order; unknown codes are skipped."""
    industries = IndustryService(session).lookup(codes)
    return IndustriesPublic(
        data=[industry_to_public(industry) for industry in industries],
        count=len(industries),
    )
