import uuid

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.market.service import MarketService
from app.modules.organization.service import OrganizationService
from app.modules.organization_profile.models import (
    OrganizationProfile,
    get_datetime_utc,
)
from app.modules.organization_profile.repository import OrganizationProfileRepository
from app.modules.organization_profile.schemas import (
    OrganizationProfileCreate,
    OrganizationProfileUpdate,
)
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

    def get(
        self, organization_id: uuid.UUID, current_user: User
    ) -> tuple[OrganizationProfile, list[uuid.UUID]]:
        profile = self._get_profile(organization_id, current_user)
        return profile, self.repository.get_market_ids(profile.id)

    def update(
        self,
        organization_id: uuid.UUID,
        data: OrganizationProfileUpdate,
        current_user: User,
    ) -> tuple[OrganizationProfile, list[uuid.UUID]]:
        profile = self._get_profile(organization_id, current_user)
        values = data.model_dump(exclude_unset=True)
        if not values:
            raise AppError(
                422,
                "empty_organization_profile_update",
                "Provide at least one profile field to update.",
            )
        market_ids = values.pop("market_ids", None)
        if "market_ids" in data.model_fields_set and market_ids is None:
            raise AppError(
                422,
                "null_organization_profile_field",
                "market_ids cannot be null; send an empty list to clear it.",
            )
        if market_ids is not None:
            self.market_service.require_ids(market_ids)
        for key in ("description", "positioning"):
            if key in values:
                text = values[key].strip() if values[key] else ""
                values[key] = text or None
        profile.sqlmodel_update(values)
        profile.updated_at = get_datetime_utc()
        try:
            saved = self.repository.update(profile, market_ids)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "organization_profile_conflict",
                "A referenced record changed while the profile was being saved.",
            ) from None
        return saved, self.repository.get_market_ids(saved.id)

    def _get_profile(
        self, organization_id: uuid.UUID, current_user: User
    ) -> OrganizationProfile:
        organization = self.organization_service.get(organization_id, current_user)
        profile = self.repository.get_by_organization(organization.id)
        if profile is None:
            raise AppError(
                404,
                "organization_profile_not_found",
                "This organization has no profile yet.",
            )
        return profile
