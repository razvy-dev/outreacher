import uuid

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.country.service import CountryService
from app.modules.industry.service import IndustryService
from app.modules.language.service import LanguageService
from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization, get_datetime_utc
from app.modules.organization.repository import OrganizationRepository
from app.modules.organization.schemas import OrganizationCreate, OrganizationUpdate
from app.modules.users.models import User


class OrganizationService:
    def __init__(self, session: Session) -> None:
        self.repository = OrganizationRepository(session)
        self.industry_service = IndustryService(session)
        self.country_service = CountryService(session)
        self.language_service = LanguageService(session)

    def create(self, data: OrganizationCreate, current_user: User) -> Organization:
        name = data.name.strip()
        if not name:
            raise AppError(
                422,
                "invalid_organization_name",
                "Organization name must contain a non-whitespace character.",
            )

        self.industry_service.require_exists(data.industry_code)
        self.country_service.require_exists(data.home_country_code)
        self.language_service.require_exists(data.primary_language_code)

        organization = Organization(
            user_id=current_user.id,
            name=name,
            website=str(data.website),
            industry_code=data.industry_code,
            home_country_code=data.home_country_code,
            primary_language_code=data.primary_language_code,
        )
        try:
            return self.repository.save(organization)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "organization_reference_conflict",
                "A referenced record changed while the organization was being saved.",
            ) from None

    def list_active(self, current_user: User) -> list[Organization]:
        return self.repository.list_active_for_user(current_user.id)

    def get(self, organization_id: uuid.UUID, current_user: User) -> Organization:
        return self._get_active_for_user(organization_id, current_user)

    def update(
        self,
        organization_id: uuid.UUID,
        data: OrganizationUpdate,
        current_user: User,
    ) -> Organization:
        organization = self._get_active_for_user(organization_id, current_user)
        values = data.model_dump(exclude_unset=True)
        if not values:
            raise AppError(
                422,
                "empty_organization_update",
                "Provide at least one organization field to update.",
            )
        if any(value is None for value in values.values()):
            raise AppError(
                422,
                "null_organization_field",
                "Organization fields cannot be set to null.",
            )
        if "name" in values:
            values["name"] = values["name"].strip()
            if not values["name"]:
                raise AppError(
                    422,
                    "invalid_organization_name",
                    "Organization name must contain a non-whitespace character.",
                )
        if "website" in values and values["website"] is not None:
            values["website"] = str(values["website"])

        self._validate_references(values)
        organization.sqlmodel_update(values)
        organization.updated_at = get_datetime_utc()
        return self._save_with_reference_error(organization)

    def soft_delete(
        self, organization_id: uuid.UUID, current_user: User
    ) -> Organization:
        organization = self._get_active_for_user(organization_id, current_user)
        organization.deletion_state = DeletionState.DELETION_REQUESTED
        organization.updated_at = get_datetime_utc()
        return self.repository.save(organization)

    def _get_active_for_user(
        self, organization_id: uuid.UUID, current_user: User
    ) -> Organization:
        organization = self.repository.get_for_user(organization_id, current_user.id)
        if organization is None:
            raise AppError(404, "organization_not_found", "Organization not found.")
        if organization.deletion_state != DeletionState.ACTIVE:
            raise AppError(
                409,
                "organization_not_active",
                "The organization is not active.",
            )
        return organization

    def _validate_references(self, values: dict[str, object]) -> None:
        if "industry_code" in values and values["industry_code"] is not None:
            self.industry_service.require_exists(str(values["industry_code"]))
        if "home_country_code" in values and values["home_country_code"] is not None:
            self.country_service.require_exists(str(values["home_country_code"]))
        if "primary_language_code" in values and values["primary_language_code"] is not None:
            self.language_service.require_exists(str(values["primary_language_code"]))

    def _save_with_reference_error(self, organization: Organization) -> Organization:
        try:
            return self.repository.save(organization)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "organization_reference_conflict",
                "A referenced record changed while the organization was being saved.",
            ) from None
