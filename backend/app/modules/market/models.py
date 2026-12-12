import uuid

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class Market(SQLModel, table=True):
    """A node from a versioned external market/audience taxonomy."""

    __tablename__ = "market"
    __table_args__ = (
        UniqueConstraint(
            "taxonomy", "source_code", name="uq_market_taxonomy_source_code"
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    taxonomy: str = Field(max_length=32, index=True)
    taxonomy_version: str = Field(max_length=16)
    source_code: str = Field(max_length=64)
    name: str = Field(max_length=512)
    parent_id: uuid.UUID | None = Field(default=None, foreign_key="market.id")
    level: int = Field(ge=1)
    source_url: str = Field(max_length=2048)


class MarketCountry(SQLModel, table=True):
    __tablename__ = "market_country"

    market_id: uuid.UUID = Field(foreign_key="market.id", primary_key=True)
    country_code: str = Field(
        foreign_key="country.alpha2_code", max_length=2, primary_key=True
    )


class MarketIndustry(SQLModel, table=True):
    __tablename__ = "market_industry"

    market_id: uuid.UUID = Field(foreign_key="market.id", primary_key=True)
    industry_code: str = Field(
        foreign_key="industry.code", max_length=10, primary_key=True
    )
