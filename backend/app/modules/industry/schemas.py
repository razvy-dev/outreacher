from sqlmodel import SQLModel

from app.modules.industry.models import Industry


class IndustryPublic(SQLModel):
    code: str
    label: str
    level: str
    parent_code: str | None
    revision: int
    language: str


class IndustriesPublic(SQLModel):
    data: list[IndustryPublic]
    count: int


def industry_to_public(industry: Industry) -> IndustryPublic:
    return IndustryPublic.model_validate(industry)
