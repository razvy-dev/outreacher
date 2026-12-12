from enum import StrEnum


class OnboardingState(StrEnum):
    DRAFT = "draft"
    PROFILE_SUBMITTED = "profile_submitted"
    APPROVED = "approved"


class DeletionState(StrEnum):
    ACTIVE = "active"
    DELETION_REQUESTED = "deletion_requested"
    PURGING = "purging"
    DELETED = "deleted"
