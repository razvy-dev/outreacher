import uuid

from fastapi import APIRouter, File, Form, UploadFile

from app.api.deps import CurrentUser, SessionDep
from app.modules.assets.enums import AssetKind
from app.modules.assets.models import Asset
from app.modules.assets.schemas import AssetPublic, AssetURLPublic
from app.modules.assets.service import AssetService
from app.modules.organization.service import OrganizationService

router = APIRouter(prefix="/assets", tags=["assets"])


@router.get("/{asset_id}", response_model=AssetPublic)
def get_asset(
    asset_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> Asset:
    return AssetService(session).get(asset_id, current_user)


@router.post("/", response_model=AssetPublic, status_code=201)
async def upload_asset(
    session: SessionDep,
    current_user: CurrentUser,
    kind: AssetKind = Form(),
    origin: str = Form(max_length=2048),
    file: UploadFile = File(),
    organization_id: uuid.UUID | None = Form(default=None),
) -> Asset:
    organization = OrganizationService(session).resolve_for_user(
        organization_id, current_user
    )
    asset_service = AssetService(session)
    try:
        return await asset_service.create_upload(
            organization_id=organization.id,
            current_user=current_user,
            file=file,
            kind=kind,
            origin=origin,
        )
    finally:
        await file.close()


@router.get("/{asset_id}/url", response_model=AssetURLPublic)
async def get_asset_url(
    asset_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> AssetURLPublic:
    url, expires_in = await AssetService(session).get_url(asset_id, current_user)
    return AssetURLPublic(asset_id=asset_id, url=url, expires_in=expires_in)
