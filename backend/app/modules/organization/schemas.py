import uuid
from datetime import datetime

from pydantic import HttpUrl
from sqlmodel import Field, SQLModel

from app.modules.organization.enums import DeletionState, OnboardingState


class OrganizationCreate(SQLModel):
    name: str = Field(min_length=1, max_length=255)
    website: HttpUrl
    industry_code: str = Field(min_length=1, max_length=10)
    home_country_code: str = Field(min_length=2, max_length=2)
    primary_language_code: str = Field(min_length=1, max_length=8)
    additional_language_codes: list[str] = Field(default_factory=list)


class OrganizationUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    website: HttpUrl | None = None
    industry_code: str | None = Field(default=None, min_length=1, max_length=10)
    home_country_code: str | None = Field(default=None, min_length=2, max_length=2)
    primary_language_code: str | None = Field(default=None, min_length=1, max_length=8)
    additional_language_codes: list[str] | None = None


class OrganizationPublic(SQLModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    website: str
    industry_code: str
    home_country_code: str
    primary_language_code: str
    additional_language_codes: list[str] = Field(default_factory=list)
    onboarding_state: OnboardingState
    deletion_state: DeletionState
    created_at: datetime | None = None
    updated_at: datetime | None = None


class OrganizationsPublic(SQLModel):
    data: list[OrganizationPublic]
    count: int
