import uuid

from sqlmodel import Session, col, select

from app.modules.organization.enums import DeletionState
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

    def save(self, organization: Organization) -> Organization:
        self.session.add(organization)
        self.session.commit()
        self.session.refresh(organization)
        return organization

    def rollback(self) -> None:
        self.session.rollback()
