import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, SessionDep
from app.modules.research.enums import SourceStatus
from app.modules.research.schemas import (
    SourceFetchRequest,
    SourceRecordDetail,
    SourceRecordsPublic,
    WikipediaSearchRequest,
)
from app.modules.research.service import ResearchService

router = APIRouter(prefix="/research", tags=["research"])


@router.post("/wikipedia/search", response_model=SourceRecordsPublic)
async def search_wikipedia(
    request: WikipediaSearchRequest,
    session: SessionDep,
    current_user: CurrentUser,
) -> SourceRecordsPublic:
    return await ResearchService(session).search_wikipedia(
        current_user=current_user,
        organization_id=request.organization_id,
        query=request.query,
        language_tag=request.language_tag,
        limit=request.limit,
    )


@router.post("/sources/{source_id}/fetch", response_model=SourceRecordDetail)
async def fetch_source(
    source_id: uuid.UUID,
    request: SourceFetchRequest,
    session: SessionDep,
    current_user: CurrentUser,
) -> SourceRecordDetail:
    return await ResearchService(session).fetch_source(
        current_user=current_user,
        organization_id=request.organization_id,
        source_id=source_id,
    )


@router.get("/sources", response_model=SourceRecordsPublic)
def list_sources(
    session: SessionDep,
    current_user: CurrentUser,
    organization_id: uuid.UUID = Query(),
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    status: SourceStatus | None = Query(default=None),
) -> SourceRecordsPublic:
    return ResearchService(session).list_sources(
        current_user=current_user,
        organization_id=organization_id,
        skip=skip,
        limit=limit,
        status=status,
    )


@router.get("/sources/{source_id}", response_model=SourceRecordDetail)
def get_source(
    source_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
    organization_id: uuid.UUID = Query(),
) -> SourceRecordDetail:
    return ResearchService(session).get_source(
        current_user=current_user,
        organization_id=organization_id,
        source_id=source_id,
    )
