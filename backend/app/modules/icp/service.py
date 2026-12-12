import uuid

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.icp.models import ICP, get_datetime_utc
from app.modules.icp.repository import ICPRepository
from app.modules.icp.schemas import ICPCreate, ICPFields, ICPPublic, ICPUpdate
from app.modules.industry.service import IndustryService
from app.modules.language.service import LanguageService
from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization
from app.modules.organization.repository import OrganizationRepository
from app.modules.users.models import User


class ICPService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = ICPRepository(session)
        self.organization_repository = OrganizationRepository(session)
        self.language_service = LanguageService(session)
        self.industry_service = IndustryService(session)

    def create(self, data: ICPCreate, current_user: User) -> ICPPublic:
        self._get_organization(data.organization_id, current_user)
        values = data.model_dump(exclude={"organization_id"})
        values["name"] = self._clean_name(values.get("name"))
        language_codes = self._unique(values.pop("language_glottocodes"))
        occupation_codes = self._unique(values.pop("occupation_codes"))
        self._validate_references(language_codes, occupation_codes)
        record = ICP(organization_id=data.organization_id, **values)
        self._validate_age_range(record.age_min, record.age_max)
        try:
            self.session.add(record)
            self.session.flush()
            self.repository.replace_languages(record.id, language_codes)
            self.repository.replace_occupations(record.id, occupation_codes)
            self.session.commit()
            self.session.refresh(record)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "icp_reference_conflict",
                "A referenced record changed while the ICP was being saved.",
            ) from None
        return self._public_data(record)

    def list_all(
        self, current_user: User, organization_id: uuid.UUID | None = None
    ) -> tuple[list[ICPPublic], int]:
        if organization_id is not None:
            self._get_organization(organization_id, current_user)
        records, count = self.repository.list_for_user(
            current_user.id, organization_id=organization_id
        )
        return [self._public_data(record) for record in records], count

    def get(self, icp_id: uuid.UUID, current_user: User) -> ICPPublic:
        return self._public_data(self._get_record(icp_id, current_user))

    def update(
        self, icp_id: uuid.UUID, data: ICPUpdate, current_user: User
    ) -> ICPPublic:
        record = self._get_record(icp_id, current_user)
        values = data.model_dump(exclude_unset=True)
        if not values:
            raise AppError(
                422, "empty_icp_update", "Provide at least one ICP field to update."
            )
        language_codes = values.pop("language_glottocodes", None)
        occupation_codes = values.pop("occupation_codes", None)
        nullable_fields = {
            "name",
            "age_min",
            "age_max",
            "minors_share",
            "gender_split",
        }
        if "name" in values:
            values["name"] = self._clean_name(values["name"])
        if any(
            value is None and key not in nullable_fields
            for key, value in values.items()
        ):
            raise AppError(422, "null_icp_field", "ICP fields cannot be set to null.")
        if language_codes is not None:
            language_codes = self._unique(language_codes)
            self._validate_references(language_codes, [])
        if occupation_codes is not None:
            occupation_codes = self._unique(occupation_codes)
            self._validate_references([], occupation_codes)
        age_min = values.get("age_min", record.age_min)
        age_max = values.get("age_max", record.age_max)
        self._validate_age_range(age_min, age_max)
        record.sqlmodel_update(values)
        record.updated_at = get_datetime_utc()
        try:
            if language_codes is not None:
                self.repository.replace_languages(record.id, language_codes)
            if occupation_codes is not None:
                self.repository.replace_occupations(record.id, occupation_codes)
            self.session.add(record)
            self.session.commit()
            self.session.refresh(record)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "icp_reference_conflict",
                "A referenced record changed while the ICP was being saved.",
            ) from None
        return self._public_data(record)

    def delete(self, icp_id: uuid.UUID, current_user: User) -> None:
        record = self._get_record(icp_id, current_user)
        self.repository.delete(record)

    def _get_record(self, icp_id: uuid.UUID, current_user: User) -> ICP:
        record = self.repository.get_for_user(icp_id, current_user.id)
        if record is None:
            raise AppError(404, "icp_not_found", "ICP not found.")
        self._get_organization(record.organization_id, current_user)
        return record

    def _get_organization(
        self, organization_id: uuid.UUID, current_user: User
    ) -> Organization:
        organization = self.organization_repository.get_for_user(
            organization_id, current_user.id
        )
        if organization is None:
            raise AppError(404, "organization_not_found", "Organization not found.")
        if organization.deletion_state != DeletionState.ACTIVE:
            raise AppError(
                409, "organization_not_active", "The organization is not active."
            )
        return organization

    def _validate_references(
        self, language_codes: list[str], occupation_codes: list[str]
    ) -> None:
        for code in language_codes:
            self.language_service.require_exists(code)
        for code in occupation_codes:
            self.industry_service.require_exists(code)

    @staticmethod
    def _clean_name(value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @staticmethod
    def _unique(values: list[str]) -> list[str]:
        return list(dict.fromkeys(values))

    @staticmethod
    def _validate_age_range(age_min: int | None, age_max: int | None) -> None:
        if age_min is not None and age_max is not None and age_min > age_max:
            raise AppError(
                422, "invalid_icp_age_range", "age_min cannot exceed age_max."
            )

    def _public_data(self, record: ICP) -> ICPPublic:
        data = ICPFields.model_validate(record, from_attributes=True).model_dump()
        data["id"] = record.id
        data["organization_id"] = record.organization_id
        data["created_at"] = record.created_at
        data["updated_at"] = record.updated_at
        data["language_glottocodes"] = self.repository.get_languages(record.id)
        data["occupation_codes"] = self.repository.get_occupations(record.id)
        return ICPPublic.model_validate(data)
