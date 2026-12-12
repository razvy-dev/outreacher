from sqlmodel import Field, SQLModel


class Country(SQLModel, table=True):
    """Country and territory reference data sourced from countries.dev."""

    __tablename__ = "country"

    alpha2_code: str = Field(primary_key=True, max_length=2)
    alpha3_code: str = Field(unique=True, index=True, max_length=3)
    name: str = Field(max_length=255, index=True)
    capital: str | None = Field(default=None, max_length=255)
    region: str | None = Field(default=None, max_length=100, index=True)
    subregion: str | None = Field(default=None, max_length=100)
