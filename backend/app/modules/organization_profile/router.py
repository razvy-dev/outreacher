import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentOrganization, CurrentUser, SessionDep
from app.modules.organization_profile.models import OrganizationProfile
from app.modules.organization_profile.schemas import (
    OrganizationProfileCreate,
    OrganizationProfilePublic,
    OrganizationProfileUpdate,
)
from app.modules.organization_profile.service import OrganizationProfileService

router = APIRouter(prefix="/organizations", tags=["organization profiles"])


def _to_public(
    profile: OrganizationProfile, market_ids: list[uuid.UUID]
) -> OrganizationProfilePublic:
    return OrganizationProfilePublic(
        id=profile.id,
        organization_id=profile.organization_id,
        description=profile.description,
        positioning=profile.positioning,
        market_ids=market_ids,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


@router.post(
    "/profile",
    response_model=OrganizationProfilePublic,
    status_code=status.HTTP_201_CREATED,
)
def create_current_organization_profile(
    session: SessionDep,
    data: OrganizationProfileCreate,
    current_user: CurrentUser,
    current_organization: CurrentOrganization,
) -> OrganizationProfilePublic:
    profile, market_ids = OrganizationProfileService(session).create(
        current_organization.id, data, current_user
    )
    return _to_public(profile, market_ids)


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
    return _to_public(profile, market_ids)


@router.get(
    "/{organization_id}/profile",
    response_model=OrganizationProfilePublic,
)
def get_organization_profile(
    organization_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> OrganizationProfilePublic:
    profile, market_ids = OrganizationProfileService(session).get(
        organization_id, current_user
    )
    return _to_public(profile, market_ids)


@router.patch(
    "/{organization_id}/profile",
    response_model=OrganizationProfilePublic,
)
def update_organization_profile(
    organization_id: uuid.UUID,
    session: SessionDep,
    data: OrganizationProfileUpdate,
    current_user: CurrentUser,
) -> OrganizationProfilePublic:
    profile, market_ids = OrganizationProfileService(session).update(
        organization_id, data, current_user
    )
    return _to_public(profile, market_ids)
