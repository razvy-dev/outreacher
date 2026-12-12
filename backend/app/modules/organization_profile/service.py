import uuid

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.market.service import MarketService
from app.modules.organization.service import OrganizationService
from app.modules.organization_profile.models import OrganizationProfile
from app.modules.organization_profile.repository import OrganizationProfileRepository
from app.modules.organization_profile.schemas import OrganizationProfileCreate
from app.modules.users.models import User


class OrganizationProfileService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = OrganizationProfileRepository(session)
        self.organization_service = OrganizationService(session)
        self.market_service = MarketService(session)

    def create(
        self,
        organization_id: uuid.UUID,
        data: OrganizationProfileCreate,
        current_user: User,
    ) -> tuple[OrganizationProfile, list[uuid.UUID]]:
        organization = self.organization_service.get(organization_id, current_user)
        self.market_service.require_ids(data.market_ids)
        profile = OrganizationProfile(
            organization_id=organization.id,
            description=data.description.strip() if data.description else None,
            positioning=data.positioning.strip() if data.positioning else None,
        )
        try:
            saved = self.repository.create(profile, data.market_ids)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "organization_profile_conflict",
                "An organization profile already exists or a reference changed while saving.",
            ) from None
        return saved, self.repository.get_market_ids(saved.id)
