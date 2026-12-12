import uuid

from sqlmodel import Session

from app.modules.organization.models import Organization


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

    def save(self, organization: Organization) -> Organization:
        self.session.add(organization)
        self.session.commit()
        self.session.refresh(organization)
        return organization

    def rollback(self) -> None:
        self.session.rollback()
