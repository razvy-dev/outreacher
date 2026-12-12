from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentOrganization, SessionDep
from app.core.schemas import Message
from app.modules.search.schemas import SearchResultsPublic
from app.modules.search.service import SearchService

router = APIRouter(prefix="/search", tags=["search"])


@router.get("/", response_model=SearchResultsPublic)
def search(
    session: SessionDep,
    current_organization: CurrentOrganization,
    q: Annotated[str, Query(max_length=200)] = "",
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> SearchResultsPublic:
    """Typo-tolerant search over the organization's products and campaigns."""
    return SearchService(session).search(q, current_organization, limit)


@router.post("/reindex", response_model=Message)
def reindex_search(
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> Message:
    """Rebuild the organization's search documents from the database."""
    SearchService(session).reindex(current_organization)
    return Message(message="Search index rebuilt successfully")
