import uuid
from datetime import datetime

from fastapi import APIRouter, File, Form, UploadFile, status

from app.api.deps import CurrentOrganization, CurrentUser, SessionDep
from app.core.schemas import Message
from app.modules.short.schemas import (
    ShortPublic,
    ShortsPublic,
    ShortUpdate,
    ShortURLPublic,
)
from app.modules.short.service import ShortService

router = APIRouter(prefix="/shorts", tags=["shorts"])


@router.get("/", response_model=ShortsPublic)
def list_shorts(
    session: SessionDep,
    current_organization: CurrentOrganization,
    campaign_id: uuid.UUID | None = None,
) -> ShortsPublic:
    records, count = ShortService(session).list_all(current_organization, campaign_id)
    return ShortsPublic(data=records, count=count)


@router.post("/", response_model=ShortPublic, status_code=status.HTTP_201_CREATED)
async def create_short(
    session: SessionDep,
    current_user: CurrentUser,
    current_organization: CurrentOrganization,
    campaign_id: uuid.UUID = Form(),
    name: str = Form(max_length=255),
    file: UploadFile = File(),
    date: datetime | None = Form(default=None),
) -> ShortPublic:
    try:
        return await ShortService(session).create(
            organization=current_organization,
            current_user=current_user,
            campaign_id=campaign_id,
            name=name,
            date=date,
            file=file,
        )
    finally:
        await file.close()


@router.get("/{short_id}", response_model=ShortPublic)
def get_short(
    short_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> ShortPublic:
    return ShortService(session).get(short_id, current_organization)


@router.get("/{short_id}/url", response_model=ShortURLPublic)
async def get_short_url(
    short_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
    current_organization: CurrentOrganization,
) -> ShortURLPublic:
    short, url, expires_in = await ShortService(session).get_url(
        short_id, current_organization, current_user
    )
    return ShortURLPublic(
        short_id=short.id, asset_id=short.asset_id, url=url, expires_in=expires_in
    )


@router.patch("/{short_id}", response_model=ShortPublic)
def update_short(
    short_id: uuid.UUID,
    session: SessionDep,
    data: ShortUpdate,
    current_organization: CurrentOrganization,
) -> ShortPublic:
    return ShortService(session).update(short_id, data, current_organization)


@router.delete("/{short_id}", response_model=Message)
async def delete_short(
    short_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> Message:
    await ShortService(session).delete(short_id, current_organization)
    return Message(message="Short deleted successfully")
