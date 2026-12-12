import uuid

from sqlmodel import Session

from app.modules.brand.repository import BrandRepository
from app.modules.icp.repository import ICPRepository
from app.modules.onboarding.schemas import OnboardingStatus, OnboardingStep
from app.modules.organization.repository import OrganizationRepository
from app.modules.organization_profile.repository import (
    OrganizationProfileRepository,
)
from app.modules.users.models import User


class OnboardingService:
    """Derives onboarding progress from the rows each setup step creates."""

    def __init__(self, session: Session) -> None:
        self.organizations = OrganizationRepository(session)
        self.profiles = OrganizationProfileRepository(session)
        self.brands = BrandRepository(session)
        self.icps = ICPRepository(session)

    def get_status(self, current_user: User) -> OnboardingStatus:
        organizations = self.organizations.list_active_for_user(current_user.id)
        if not organizations:
            return OnboardingStatus(
                is_complete=False,
                next_step=OnboardingStep.ORGANIZATION,
            )

        first_incomplete: OnboardingStatus | None = None
        for organization in organizations:
            step = self._missing_step(organization.id, current_user.id)
            if step is None:
                return OnboardingStatus(
                    is_complete=True,
                    organization_id=organization.id,
                )
            if first_incomplete is None:
                first_incomplete = OnboardingStatus(
                    is_complete=False,
                    next_step=step,
                    organization_id=organization.id,
                )
        assert first_incomplete is not None
        return first_incomplete

    def _missing_step(
        self, organization_id: uuid.UUID, user_id: uuid.UUID
    ) -> OnboardingStep | None:
        if self.profiles.get_by_organization(organization_id) is None:
            return OnboardingStep.PROFILE
        if not self.brands.exists_for_organization(organization_id):
            return OnboardingStep.BRAND
        _, icp_count = self.icps.list_for_user(
            user_id, organization_id=organization_id
        )
        if icp_count == 0:
            return OnboardingStep.ICP
        return None
