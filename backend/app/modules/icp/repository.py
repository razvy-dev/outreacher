import uuid

from sqlmodel import Session, col, select

from app.modules.icp.models import ICP, ICPLanguage, ICPOccupation
from app.modules.organization.models import Organization


class ICPRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_for_user(self, icp_id: uuid.UUID, user_id: uuid.UUID) -> ICP | None:
        statement = (
            select(ICP)
            .join(Organization, col(Organization.id) == col(ICP.organization_id))
            .where(col(ICP.id) == icp_id, col(Organization.user_id) == user_id)
        )
        return self.session.exec(statement).first()

    def list_for_user(
        self, user_id: uuid.UUID, *, organization_id: uuid.UUID | None = None
    ) -> tuple[list[ICP], int]:
        statement = (
            select(ICP)
            .join(Organization, col(Organization.id) == col(ICP.organization_id))
            .where(col(Organization.user_id) == user_id)
        )
        if organization_id is not None:
            statement = statement.where(col(ICP.organization_id) == organization_id)
        statement = statement.order_by(col(ICP.created_at), col(ICP.id))
        records = list(self.session.exec(statement).all())
        return records, len(records)

    def get_languages(self, icp_id: uuid.UUID) -> list[str]:
        statement = select(ICPLanguage.language_glottocode).where(
            col(ICPLanguage.icp_id) == icp_id
        )
        return list(self.session.exec(statement).all())

    def get_occupations(self, icp_id: uuid.UUID) -> list[str]:
        statement = select(ICPOccupation.industry_code).where(
            col(ICPOccupation.icp_id) == icp_id
        )
        return list(self.session.exec(statement).all())

    def replace_languages(self, icp_id: uuid.UUID, codes: list[str]) -> None:
        for language_row in self.session.exec(
            select(ICPLanguage).where(col(ICPLanguage.icp_id) == icp_id)
        ).all():
            self.session.delete(language_row)
        self.session.add_all(
            [ICPLanguage(icp_id=icp_id, language_glottocode=code) for code in codes]
        )

    def replace_occupations(self, icp_id: uuid.UUID, codes: list[str]) -> None:
        for occupation_row in self.session.exec(
            select(ICPOccupation).where(col(ICPOccupation.icp_id) == icp_id)
        ).all():
            self.session.delete(occupation_row)
        self.session.add_all(
            [ICPOccupation(icp_id=icp_id, industry_code=code) for code in codes]
        )

    def save(self, record: ICP) -> ICP:
        self.session.add(record)
        self.session.commit()
        self.session.refresh(record)
        return record

    def delete(self, record: ICP) -> None:
        for language_row in self.session.exec(
            select(ICPLanguage).where(col(ICPLanguage.icp_id) == record.id)
        ).all():
            self.session.delete(language_row)
        for occupation_row in self.session.exec(
            select(ICPOccupation).where(col(ICPOccupation.icp_id) == record.id)
        ).all():
            self.session.delete(occupation_row)
        self.session.delete(record)
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
