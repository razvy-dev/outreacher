from sqlalchemy import JSON
from sqlmodel import Field, SQLModel


class Language(SQLModel, table=True):
    """Glottolog language catalogue record with its stable Glottocode."""

    __tablename__ = "language"

    glottocode: str = Field(primary_key=True, max_length=8)
    iso639_3: str | None = Field(default=None, index=True, max_length=3)
    name: str = Field(max_length=255, index=True)
    level: str = Field(default="language", max_length=16)
    family_glottocode: str | None = Field(default=None, max_length=8)
    parent_glottocode: str | None = Field(default=None, max_length=8)
    latitude: float | None = None
    longitude: float | None = None
    countries: list[str] = Field(default_factory=list, sa_type=JSON)
    catalogue_version: str = Field(default="5.4", max_length=16)
