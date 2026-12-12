import uuid

from app.modules.organization.service import Organization
from sqlmodel import Session, col, func, select

class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, org_id: uuid.UUID) -> Organization | None:
        return self.session.get(Organization, org_id)

    def save(self, org: Organization) -> Organization:
        self.session.add(org)
        self.session.commit()
        self.session.refresh(org)
        return org

    def delete(self, org: Organization) -> None:
        self.session.delete(org)
        self.session.commit()

    def edit(self, org: Organization) -> Organization:
        self.session.add(org)
        self.session.commit()
        self.session.refresh(org)
        return org
