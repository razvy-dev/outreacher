from sqlalchemy import String, cast
from sqlmodel import Session, case, col, func, or_, select

from app.modules.language.models import Language


class LanguageRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def exists(self, glottocode: str) -> bool:
        return self.session.get(Language, glottocode) is not None

    def get_by_iso639_3(self, iso639_3: str) -> Language | None:
        statement = (
            select(Language)
            .where(col(Language.iso639_3) == iso639_3)
            .order_by(col(Language.glottocode))
        )
        return self.session.exec(statement).first()

    def get_first_for_country(self, alpha2_code: str) -> Language | None:
        statement = (
            select(Language)
            .where(cast(col(Language.countries), String).contains(f'"{alpha2_code}"'))
            .order_by(col(Language.name), col(Language.glottocode))
        )
        for language in self.session.exec(statement).all():
            if alpha2_code in language.countries:
                return language
        return None

    def list_languages(self, *, skip: int, limit: int) -> tuple[list[Language], int]:
        count = self.session.exec(select(func.count()).select_from(Language)).one()
        statement = (
            select(Language)
            .order_by(col(Language.name), col(Language.glottocode))
            .offset(skip)
            .limit(limit)
        )
        return list(self.session.exec(statement).all()), count

    def search_languages(
        self, *, query: str, skip: int, limit: int
    ) -> tuple[list[Language], int]:
        pattern = f"%{query}%"
        filters = or_(
            col(Language.name).ilike(pattern),
            col(Language.glottocode).ilike(pattern),
            col(Language.iso639_3).ilike(pattern),
        )
        count = self.session.exec(
            select(func.count()).select_from(Language).where(filters)
        ).one()
        statement = (
            select(Language)
            .where(filters)
            .order_by(
                case((col(Language.name).ilike(f"{query}%"), 0), else_=1),
                col(Language.name),
                col(Language.glottocode),
            )
            .offset(skip)
            .limit(limit)
        )
        return list(self.session.exec(statement).all()), count

    def get_by_codes(self, codes: list[str]) -> list[Language]:
        if not codes:
            return []
        statement = select(Language).where(col(Language.glottocode).in_(codes))
        records = {record.glottocode: record for record in self.session.exec(statement)}
        return [records[code] for code in dict.fromkeys(codes) if code in records]
