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
from app.modules.organization.schemas import (
    OrganizationCreate,
    OrganizationPublic,
    OrganizationUpdate,
)
from app.modules.users.models import User


class OrganizationService:
    def __init__(self, session: Session) -> None:
        self.session = session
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
        additional_languages = self._normalize_additional_languages(
            data.additional_language_codes,
            primary_language_code=data.primary_language_code,
        )
        for code in additional_languages:
            self.language_service.require_exists(code)

        organization = Organization(
            user_id=current_user.id,
            name=name,
            website=str(data.website),
            industry_code=data.industry_code,
            home_country_code=data.home_country_code,
            primary_language_code=data.primary_language_code,
        )
        try:
            self.session.add(organization)
            self.session.flush()
            if additional_languages:
                self.repository.replace_additional_languages(
                    organization.id, additional_languages
                )
            self.session.commit()
            self.session.refresh(organization)
            return organization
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

    def get_current_for_user(self, current_user: User) -> Organization:
        organization = self.repository.get_active_for_user(current_user.id)
        if organization is None:
            raise AppError(404, "organization_not_found", "Organization not found.")
        return organization

    def resolve_for_user(
        self, organization_id: uuid.UUID | None, current_user: User
    ) -> Organization:
        if organization_id is None:
            return self.get_current_for_user(current_user)
        return self._get_active_for_user(organization_id, current_user)

    def to_public(self, organization: Organization) -> OrganizationPublic:
        additional_language_codes = self.repository.get_additional_language_codes(
            organization.id
        )
        return OrganizationPublic(
            id=organization.id,
            user_id=organization.user_id,
            name=organization.name,
            website=organization.website,
            industry_code=organization.industry_code,
            home_country_code=organization.home_country_code,
            primary_language_code=organization.primary_language_code,
            additional_language_codes=additional_language_codes,
            onboarding_state=organization.onboarding_state,
            deletion_state=organization.deletion_state,
            created_at=organization.created_at,
            updated_at=organization.updated_at,
        )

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

        has_additional_languages = "additional_language_codes" in values
        raw_additional_languages = values.pop("additional_language_codes", None)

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
        effective_primary = str(
            values.get("primary_language_code", organization.primary_language_code)
        )
        normalized_additional: list[str] | None = None
        if has_additional_languages and raw_additional_languages is not None:
            normalized_additional = self._normalize_additional_languages(
                raw_additional_languages,
                primary_language_code=effective_primary,
            )
            for code in normalized_additional:
                self.language_service.require_exists(code)

        organization.sqlmodel_update(values)
        organization.updated_at = get_datetime_utc()
        try:
            self.session.add(organization)
            if normalized_additional is not None:
                self.repository.replace_additional_languages(
                    organization.id, normalized_additional
                )
            elif "primary_language_code" in values:
                self.repository.remove_additional_language(
                    organization.id, effective_primary
                )
            self.session.commit()
            self.session.refresh(organization)
            return organization
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "organization_reference_conflict",
                "A referenced record changed while the organization was being saved.",
            ) from None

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
        if (
            "primary_language_code" in values
            and values["primary_language_code"] is not None
        ):
            self.language_service.require_exists(str(values["primary_language_code"]))

    @staticmethod
    def _normalize_additional_languages(
        language_codes: list[str], *, primary_language_code: str
    ) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = {primary_language_code}
        for raw_code in language_codes:
            code = raw_code.strip()
            if not code or code in seen:
                continue
            seen.add(code)
            normalized.append(code)
        return normalized
