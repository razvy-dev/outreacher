import uuid

from sqlmodel import Session, col, delete, select

from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization, OrganizationLanguage


class OrganizationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_for_user(
        self, organization_id: uuid.UUID, user_id: uuid.UUID
    ) -> Organization | None:
        organization = self.session.get(Organization, organization_id)
        if organization is None or organization.user_id != user_id:
            return None
        return organization

    def list_active_for_user(self, user_id: uuid.UUID) -> list[Organization]:
        statement = (
            select(Organization)
            .where(
                col(Organization.user_id) == user_id,
                col(Organization.deletion_state) == DeletionState.ACTIVE,
            )
            .order_by(col(Organization.created_at).desc(), col(Organization.id))
        )
        return list(self.session.exec(statement).all())

    def get_active_for_user(self, user_id: uuid.UUID) -> Organization | None:
        statement = (
            select(Organization)
            .where(
                col(Organization.user_id) == user_id,
                col(Organization.deletion_state) == DeletionState.ACTIVE,
            )
            .order_by(col(Organization.created_at).desc(), col(Organization.id).desc())
        )
        return self.session.exec(statement).first()

    def get_additional_language_codes(self, organization_id: uuid.UUID) -> list[str]:
        statement = (
            select(OrganizationLanguage.language_glottocode)
            .where(col(OrganizationLanguage.organization_id) == organization_id)
            .order_by(col(OrganizationLanguage.language_glottocode))
        )
        return list(self.session.exec(statement).all())

    def replace_additional_languages(
        self, organization_id: uuid.UUID, language_codes: list[str]
    ) -> None:
        self.session.exec(
            delete(OrganizationLanguage).where(
                col(OrganizationLanguage.organization_id) == organization_id
            )
        )
        for code in language_codes:
            self.session.add(
                OrganizationLanguage(
                    organization_id=organization_id,
                    language_glottocode=code,
                )
            )

    def remove_additional_language(
        self, organization_id: uuid.UUID, language_code: str
    ) -> None:
        self.session.exec(
            delete(OrganizationLanguage).where(
                col(OrganizationLanguage.organization_id) == organization_id,
                col(OrganizationLanguage.language_glottocode) == language_code,
            )
        )

    def save(self, organization: Organization) -> Organization:
        self.session.add(organization)
        self.session.commit()
        self.session.refresh(organization)
        return organization

    def rollback(self) -> None:
        self.session.rollback()
