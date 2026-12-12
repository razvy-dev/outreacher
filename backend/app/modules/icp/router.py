import uuid

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, SessionDep
from app.core.schemas import Message
from app.modules.icp.schemas import ICPCreate, ICPPublic, ICPSPublic, ICPUpdate
from app.modules.icp.service import ICPService

router = APIRouter(prefix="/icps", tags=["icps"])


@router.get("/", response_model=ICPSPublic)
def list_icps(
    session: SessionDep,
    current_user: CurrentUser,
    organization_id: uuid.UUID | None = Query(default=None),
) -> ICPSPublic:
    records, count = ICPService(session).list_all(
        current_user, organization_id=organization_id
    )
    return ICPSPublic(data=records, count=count)


@router.post("/", response_model=ICPPublic, status_code=status.HTTP_201_CREATED)
def create_icp(
    session: SessionDep,
    data: ICPCreate,
    current_user: CurrentUser,
) -> ICPPublic:
    return ICPService(session).create(data, current_user)


@router.get("/{icp_id}", response_model=ICPPublic)
def get_icp(
    icp_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> ICPPublic:
    return ICPService(session).get(icp_id, current_user)


@router.patch("/{icp_id}", response_model=ICPPublic)
def update_icp(
    icp_id: uuid.UUID,
    session: SessionDep,
    data: ICPUpdate,
    current_user: CurrentUser,
) -> ICPPublic:
    return ICPService(session).update(icp_id, data, current_user)


@router.delete("/{icp_id}", response_model=Message)
def delete_icp(
    icp_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> Message:
    ICPService(session).delete(icp_id, current_user)
    return Message(message="ICP deleted successfully")
