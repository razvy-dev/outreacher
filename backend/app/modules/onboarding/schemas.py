import uuid
from enum import StrEnum

from sqlmodel import SQLModel


class OnboardingStep(StrEnum):
    ORGANIZATION = "organization"
    PROFILE = "profile"
    BRAND = "brand"
    ICP = "icp"


class OnboardingStatus(SQLModel):
    is_complete: bool
    next_step: OnboardingStep | None = None
    organization_id: uuid.UUID | None = None
