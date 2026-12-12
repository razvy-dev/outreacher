import json
import uuid

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import ValidationError
from sqlmodel import SQLModel

from app.api.deps import CurrentUser, SessionDep
from app.core.exceptions import AppError
from app.modules.brand.schemas import BrandCreate, BrandPublic, BrandUpdate
from app.modules.brand.service import BrandService

router = APIRouter(prefix="/brands", tags=["brands"])


def _parse_brand_payload[PayloadT: SQLModel](
    raw: str, schema: type[PayloadT]
) -> PayloadT:
    try:
        return schema.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise AppError(
            422,
            "invalid_brand_payload",
            "Brand form field must contain valid brand JSON.",
        ) from exc


async def _close_files(
    logo_files: list[UploadFile],
    font_files: list[UploadFile],
    brand_guide_file: UploadFile | None,
) -> None:
    for file in [
        *logo_files,
        *font_files,
        *([brand_guide_file] if brand_guide_file else []),
    ]:
        await file.close()


@router.post("/", response_model=BrandPublic, status_code=201)
async def create_brand(
    session: SessionDep,
    current_user: CurrentUser,
    brand: str = Form(),
    logo_files: list[UploadFile] = File(default=[]),
    font_files: list[UploadFile] = File(default=[]),
    brand_guide_file: UploadFile | None = File(default=None),
) -> BrandPublic:
    try:
        data = _parse_brand_payload(brand, BrandCreate)
        return await BrandService(session).create(
            data,
            current_user,
            logo_files=logo_files,
            font_files=font_files,
            brand_guide_file=brand_guide_file,
        )
    finally:
        await _close_files(logo_files, font_files, brand_guide_file)


@router.get("/organization/{organization_id}", response_model=BrandPublic)
def get_organization_brand(
    organization_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> BrandPublic:
    return BrandService(session).get_for_organization(organization_id, current_user)


@router.patch("/{brand_id}", response_model=BrandPublic)
async def update_brand(
    brand_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
    brand: str = Form(),
    logo_files: list[UploadFile] = File(default=[]),
    font_files: list[UploadFile] = File(default=[]),
    brand_guide_file: UploadFile | None = File(default=None),
) -> BrandPublic:
    """Update a brand. `brand` is `BrandUpdate` JSON; files are added, and a
    new brand guide replaces the current one."""
    try:
        data = _parse_brand_payload(brand, BrandUpdate)
        return await BrandService(session).update(
            brand_id,
            data,
            current_user,
            logo_files=logo_files,
            font_files=font_files,
            brand_guide_file=brand_guide_file,
        )
    finally:
        await _close_files(logo_files, font_files, brand_guide_file)
