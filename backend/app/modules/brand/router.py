import json

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import ValidationError

from app.api.deps import CurrentUser, SessionDep
from app.core.exceptions import AppError
from app.modules.brand.schemas import BrandCreate, BrandPublic
from app.modules.brand.service import BrandService

router = APIRouter(prefix="/brands", tags=["brands"])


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
        try:
            data = BrandCreate.model_validate(json.loads(brand))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise AppError(
                422,
                "invalid_brand_payload",
                "Brand form field must contain valid brand JSON.",
            ) from exc

        return await BrandService(session).create(
            data,
            current_user,
            logo_files=logo_files,
            font_files=font_files,
            brand_guide_file=brand_guide_file,
        )
    finally:
        for file in [
            *logo_files,
            *font_files,
            *([brand_guide_file] if brand_guide_file else []),
        ]:
            await file.close()
