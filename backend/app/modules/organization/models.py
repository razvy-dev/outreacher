import uuid
from datetime import UTC, datetime

from sqlalchemy import Column, Enum
from sqlmodel import Field, SQLModel

from app.modules.organization.enums import DeletionState, OnboardingState


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


class Organization(SQLModel, table=True):
    __tablename__ = "organization"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="user.id", index=True)
    name: str = Field(max_length=255)
    website: str = Field(max_length=2048)
    industry_code: str = Field(foreign_key="industry.code", max_length=10)
    home_country_code: str = Field(foreign_key="country.alpha2_code", max_length=2)
    primary_language_code: str = Field(foreign_key="language.glottocode", max_length=8)
    onboarding_state: OnboardingState = Field(
        default=OnboardingState.DRAFT,
        sa_column=Column(
            Enum(
                OnboardingState,
                name="organization_onboarding_state",
                native_enum=False,
                values_callable=lambda enum_type: [item.value for item in enum_type],
            ),
            nullable=False,
        ),
    )
    deletion_state: DeletionState = Field(
        default=DeletionState.ACTIVE,
        sa_column=Column(
            Enum(
                DeletionState,
                name="organization_deletion_state",
                native_enum=False,
                values_callable=lambda enum_type: [item.value for item in enum_type],
            ),
            nullable=False,
        ),
    )
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    updated_at: datetime | None = Field(default_factory=get_datetime_utc)


class OrganizationLanguage(SQLModel, table=True):
    __tablename__ = "organization_language"

    organization_id: uuid.UUID = Field(
        foreign_key="organization.id", primary_key=True, ondelete="CASCADE"
    )
    language_glottocode: str = Field(
        foreign_key="language.glottocode", primary_key=True, max_length=8
    )
