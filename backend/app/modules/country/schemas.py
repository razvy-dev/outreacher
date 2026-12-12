from sqlmodel import SQLModel

from app.modules.country.models import Country


class CountryPublic(SQLModel):
    alpha2_code: str
    alpha3_code: str
    name: str
    capital: str | None
    region: str | None
    subregion: str | None


class CountriesPublic(SQLModel):
    data: list[CountryPublic]
    count: int


def country_to_public(country: Country) -> CountryPublic:
    return CountryPublic.model_validate(country)
