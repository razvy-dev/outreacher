from fastapi import APIRouter

from app.api.deps import CurrentUser, SessionDep
from app.modules.onboarding.schemas import OnboardingStatus
from app.modules.onboarding.service import OnboardingService

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


@router.get("/status", response_model=OnboardingStatus)
def read_onboarding_status(
    session: SessionDep,
    current_user: CurrentUser,
) -> OnboardingStatus:
    return OnboardingService(session).get_status(current_user)
