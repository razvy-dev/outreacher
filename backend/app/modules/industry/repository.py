from sqlmodel import Session, col, func, or_, select

from app.modules.industry.models import Industry


class IndustryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def exists(self, code: str) -> bool:
        return self.session.get(Industry, code) is not None

    def list_industries(self, *, skip: int, limit: int) -> tuple[list[Industry], int]:
        count = self.session.exec(select(func.count()).select_from(Industry)).one()
        statement = (
            select(Industry).order_by(col(Industry.code)).offset(skip).limit(limit)
        )
        return list(self.session.exec(statement).all()), count

    def search_industries(
        self, *, query: str, skip: int, limit: int
    ) -> tuple[list[Industry], int]:
        pattern = f"%{query}%"
        filters = or_(
            col(Industry.code).ilike(pattern),
            col(Industry.label).ilike(pattern),
        )
        count = self.session.exec(
            select(func.count()).select_from(Industry).where(filters)
        ).one()
        statement = (
            select(Industry)
            .where(filters)
            .order_by(col(Industry.label), col(Industry.code))
            .offset(skip)
            .limit(limit)
        )
        return list(self.session.exec(statement).all()), count
