import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, SessionDep
from app.core.schemas import Message
from app.modules.organization.schemas import (
    OrganizationCreate,
    OrganizationPublic,
    OrganizationsPublic,
    OrganizationUpdate,
)
from app.modules.organization.service import OrganizationService

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("/", response_model=OrganizationsPublic)
def list_organizations(
    session: SessionDep,
    current_user: CurrentUser,
) -> OrganizationsPublic:
    service = OrganizationService(session)
    organizations = service.list_active(current_user)
    return OrganizationsPublic(
        # to_public loads additional_language_codes, which model_validate drops.
        data=[service.to_public(item) for item in organizations],
        count=len(organizations),
    )


@router.get("/me", response_model=OrganizationPublic)
def get_current_organization(
    session: SessionDep,
    current_user: CurrentUser,
) -> OrganizationPublic:
    service = OrganizationService(session)
    return service.to_public(service.get_current_for_user(current_user))


@router.get("/{organization_id}", response_model=OrganizationPublic)
def get_organization(
    organization_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> OrganizationPublic:
    service = OrganizationService(session)
    return service.to_public(service.get(organization_id, current_user))


@router.post(
    "/", response_model=OrganizationPublic, status_code=status.HTTP_201_CREATED
)
def create_organization(
    session: SessionDep,
    data: OrganizationCreate,
    current_user: CurrentUser,
) -> OrganizationPublic:
    service = OrganizationService(session)
    return service.to_public(service.create(data, current_user))


@router.patch("/{organization_id}", response_model=OrganizationPublic)
def update_organization(
    organization_id: uuid.UUID,
    session: SessionDep,
    data: OrganizationUpdate,
    current_user: CurrentUser,
) -> OrganizationPublic:
    service = OrganizationService(session)
    return service.to_public(service.update(organization_id, data, current_user))


@router.delete("/{organization_id}", response_model=Message)
def delete_organization(
    organization_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> Message:
    OrganizationService(session).soft_delete(organization_id, current_user)
    return Message(message="Organization deletion requested successfully")
