from sqlmodel import Session, case, col, func, or_, select

from app.modules.country.models import Country


class CountryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def exists(self, alpha2_code: str) -> bool:
        return self.session.get(Country, alpha2_code) is not None

    def list_countries(self, *, skip: int, limit: int) -> tuple[list[Country], int]:
        count = self.session.exec(select(func.count()).select_from(Country)).one()
        statement = (
            select(Country)
            .order_by(col(Country.name), col(Country.alpha2_code))
            .offset(skip)
            .limit(limit)
        )
        return list(self.session.exec(statement).all()), count

    def search_countries(
        self, *, query: str, skip: int, limit: int
    ) -> tuple[list[Country], int]:
        pattern = f"%{query}%"
        filters = or_(
            col(Country.name).ilike(pattern),
            col(Country.alpha2_code).ilike(pattern),
            col(Country.alpha3_code).ilike(pattern),
        )
        count = self.session.exec(
            select(func.count()).select_from(Country).where(filters)
        ).one()
        statement = (
            select(Country)
            .where(filters)
            .order_by(
                case((col(Country.name).ilike(f"{query}%"), 0), else_=1),
                col(Country.name),
                col(Country.alpha2_code),
            )
            .offset(skip)
            .limit(limit)
        )
        return list(self.session.exec(statement).all()), count

    def get_by_codes(self, codes: list[str]) -> list[Country]:
        if not codes:
            return []
        statement = select(Country).where(col(Country.alpha2_code).in_(codes))
        records = {
            record.alpha2_code: record for record in self.session.exec(statement)
        }
        return [records[code] for code in dict.fromkeys(codes) if code in records]
