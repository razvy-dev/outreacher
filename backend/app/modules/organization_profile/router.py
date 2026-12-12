import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, SessionDep
from app.modules.organization_profile.schemas import (
    OrganizationProfileCreate,
    OrganizationProfilePublic,
)
from app.modules.organization_profile.service import OrganizationProfileService

router = APIRouter(prefix="/organizations", tags=["organization profiles"])


@router.post(
    "/{organization_id}/profile",
    response_model=OrganizationProfilePublic,
    status_code=status.HTTP_201_CREATED,
)
def create_organization_profile(
    organization_id: uuid.UUID,
    session: SessionDep,
    data: OrganizationProfileCreate,
    current_user: CurrentUser,
) -> OrganizationProfilePublic:
    profile, market_ids = OrganizationProfileService(session).create(
        organization_id, data, current_user
    )
    return OrganizationProfilePublic(
        id=profile.id,
        organization_id=profile.organization_id,
        description=profile.description,
        positioning=profile.positioning,
        market_ids=market_ids,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )
