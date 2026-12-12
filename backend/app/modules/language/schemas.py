from sqlmodel import SQLModel

from app.modules.language.models import Language


class LanguagePublic(SQLModel):
    glottocode: str
    iso639_3: str | None
    name: str
    level: str
    family_glottocode: str | None
    parent_glottocode: str | None
    latitude: float | None
    longitude: float | None
    countries: list[str]
    catalogue_version: str


class LanguagesPublic(SQLModel):
    data: list[LanguagePublic]
    count: int
    attribution: str


def language_to_public(language: Language) -> LanguagePublic:
    return LanguagePublic.model_validate(language)
