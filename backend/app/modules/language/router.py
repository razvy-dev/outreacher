from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.modules.language.schemas import LanguagesPublic, language_to_public
from app.modules.language.service import LanguageService

router = APIRouter(prefix="/languages", tags=["languages"])


@router.get("/", response_model=LanguagesPublic)
def read_languages(
    session: SessionDep,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> LanguagesPublic:
    languages, count = LanguageService(session).list_languages(skip=skip, limit=limit)
    return LanguagesPublic(
        data=[language_to_public(language) for language in languages],
        count=count,
        attribution="Glottolog 5.4 (CC BY 4.0)",
    )


@router.get("/search", response_model=LanguagesPublic)
def search_languages(
    session: SessionDep,
    q: Annotated[str, Query(min_length=1, max_length=255, pattern=r".*\S.*")],
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> LanguagesPublic:
    languages, count = LanguageService(session).search_languages(
        query=q, skip=skip, limit=limit
    )
    return LanguagesPublic(
        data=[language_to_public(language) for language in languages],
        count=count,
        attribution="Glottolog 5.4 (CC BY 4.0)",
    )
