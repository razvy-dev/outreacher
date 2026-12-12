import uuid
from datetime import datetime

from pydantic import model_validator
from sqlmodel import Field, SQLModel

from app.modules.icp.enums import (
    DiscoveryChannel,
    GroupType,
    Payer,
    Platform,
    PurchasingPower,
)


class ICPFields(SQLModel):
    name: str | None = Field(default=None, max_length=120)
    age_min: int | None = Field(default=None, ge=0, le=120)
    age_max: int | None = Field(default=None, ge=0, le=120)
    minors_share: float | None = Field(default=None, ge=0, le=100)
    gender_split: dict[str, float] | None = None
    purchasing_power: PurchasingPower = PurchasingPower.UNKNOWN
    payer: Payer = Payer.UNKNOWN
    group_types: list[GroupType] = Field(default_factory=list)
    motivations: list[str] = Field(default_factory=list)
    pain_points: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    platforms: list[Platform] = Field(default_factory=list)
    discovery_channels: list[DiscoveryChannel] = Field(default_factory=list)
    language_glottocodes: list[str] = Field(default_factory=list)
    occupation_codes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_age_range(self) -> ICPFields:
        if (
            self.age_min is not None
            and self.age_max is not None
            and self.age_min > self.age_max
        ):
            raise ValueError("age_min cannot exceed age_max")
        return self


class ICPCreate(ICPFields):
    organization_id: uuid.UUID | None = None


class ICPUpdate(SQLModel):
    name: str | None = Field(default=None, max_length=120)
    age_min: int | None = Field(default=None, ge=0, le=120)
    age_max: int | None = Field(default=None, ge=0, le=120)
    minors_share: float | None = Field(default=None, ge=0, le=100)
    gender_split: dict[str, float] | None = None
    purchasing_power: PurchasingPower | None = None
    payer: Payer | None = None
    group_types: list[GroupType] | None = None
    motivations: list[str] | None = None
    pain_points: list[str] | None = None
    interests: list[str] | None = None
    platforms: list[Platform] | None = None
    discovery_channels: list[DiscoveryChannel] | None = None
    language_glottocodes: list[str] | None = None
    occupation_codes: list[str] | None = None


class ICPPublic(ICPFields):
    id: uuid.UUID
    organization_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class ICPSPublic(SQLModel):
    data: list[ICPPublic]
    count: int
