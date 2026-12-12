from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.modules.country.schemas import CountriesPublic, country_to_public
from app.modules.country.service import CountryService
from app.modules.language.schemas import LanguagePublic, language_to_public

router = APIRouter(prefix="/countries", tags=["countries"])


@router.get("/", response_model=CountriesPublic)
def read_countries(
    session: SessionDep,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> CountriesPublic:
    countries, count = CountryService(session).list_countries(skip=skip, limit=limit)
    return CountriesPublic(
        data=[country_to_public(country) for country in countries], count=count
    )


@router.get("/search", response_model=CountriesPublic)
def search_countries(
    session: SessionDep,
    q: Annotated[str, Query(min_length=1, max_length=255, pattern=r".*\S.*")],
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> CountriesPublic:
    countries, count = CountryService(session).search_countries(
        query=q, skip=skip, limit=limit
    )
    return CountriesPublic(
        data=[country_to_public(country) for country in countries], count=count
    )


@router.get("/lookup", response_model=CountriesPublic)
def lookup_countries(
    session: SessionDep,
    codes: Annotated[list[str], Query(max_length=200)],
) -> CountriesPublic:
    """Countries for the given alpha-2 codes; unknown codes are skipped."""
    countries = CountryService(session).lookup(codes)
    return CountriesPublic(
        data=[country_to_public(country) for country in countries],
        count=len(countries),
    )


@router.get("/{alpha2_code}/default-language", response_model=LanguagePublic | None)
def read_country_default_language(
    alpha2_code: str,
    session: SessionDep,
) -> LanguagePublic | None:
    language = CountryService(session).get_default_language(alpha2_code)
    if language is None:
        return None
    return language_to_public(language)
