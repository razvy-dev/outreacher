import uuid

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, SessionDep
from app.modules.creators.schemas import (
    CreatorCreate,
    CreatorPublic,
    CreatorSearchResponse,
    CreatorUpdate,
)
from app.modules.creators.service import CreatorService

router = APIRouter(prefix="/creators", tags=["creators"])


@router.post("/", response_model=CreatorPublic, status_code=201)
def create_creator(
    session: SessionDep,
    current_user: CurrentUser,
    data: CreatorCreate,
) -> CreatorPublic:
    return CreatorService(session).create(data, current_user)


@router.get("/", response_model=list[CreatorPublic])
def list_creators(
    session: SessionDep,
    current_user: CurrentUser,
    organization_id: uuid.UUID = Query(...),
) -> list[CreatorPublic]:
    return CreatorService(session).list_for_organization(organization_id, current_user)


@router.get("/{creator_id}", response_model=CreatorPublic)
def get_creator(
    session: SessionDep,
    current_user: CurrentUser,
    creator_id: uuid.UUID,
    organization_id: uuid.UUID = Query(...),
) -> CreatorPublic:
    return CreatorService(session).get(creator_id, organization_id, current_user)


@router.patch("/{creator_id}", response_model=CreatorPublic)
def update_creator(
    session: SessionDep,
    current_user: CurrentUser,
    creator_id: uuid.UUID,
    data: CreatorUpdate,
    organization_id: uuid.UUID = Query(...),
) -> CreatorPublic:
    return CreatorService(session).update(
        creator_id, organization_id, data, current_user
    )


@router.delete("/{creator_id}", status_code=204)
def delete_creator(
    session: SessionDep,
    current_user: CurrentUser,
    creator_id: uuid.UUID,
    organization_id: uuid.UUID = Query(...),
) -> None:
    CreatorService(session).delete(creator_id, organization_id, current_user)


@router.get("/search/", response_model=CreatorSearchResponse)
async def search_creators(
    session: SessionDep,
    current_user: CurrentUser,  # noqa: ARG001
    q: str = Query(..., min_length=1),
) -> CreatorSearchResponse:
    return await CreatorService(session).search(q)


@router.post("/search/save-first/", response_model=CreatorPublic, status_code=201)
async def search_and_save_first(
    session: SessionDep,
    current_user: CurrentUser,
    q: str = Query(..., min_length=1),
    organization_id: uuid.UUID = Query(...),
) -> CreatorPublic:
    return await CreatorService(session).search_and_save_first(
        q, organization_id, current_user
    )
