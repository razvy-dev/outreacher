import uuid

from sqlmodel import Session, col, func, or_, select

from app.modules.market.models import Market


class MarketRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_ids(self, market_ids: list[uuid.UUID]) -> list[Market]:
        if not market_ids:
            return []
        statement = select(Market).where(col(Market.id).in_(market_ids))
        return list(self.session.exec(statement).all())

    def list_markets(
        self, *, skip: int, limit: int, taxonomy: str | None
    ) -> tuple[list[Market], int]:
        statement = select(Market)
        count_statement = select(func.count()).select_from(Market)
        if taxonomy:
            statement = statement.where(col(Market.taxonomy) == taxonomy)
            count_statement = count_statement.where(col(Market.taxonomy) == taxonomy)
        count = self.session.exec(count_statement).one()
        statement = (
            statement.order_by(
                col(Market.taxonomy),
                col(Market.level),
                col(Market.name),
                col(Market.source_code),
            )
            .offset(skip)
            .limit(limit)
        )
        return list(self.session.exec(statement).all()), count

    def search_markets(
        self,
        *,
        query: str,
        skip: int,
        limit: int,
        taxonomy: str | None,
    ) -> tuple[list[Market], int]:
        pattern = f"%{query}%"
        filters = or_(
            col(Market.name).ilike(pattern),
            col(Market.source_code).ilike(pattern),
        )
        if taxonomy:
            filters = filters & (col(Market.taxonomy) == taxonomy)
        count = self.session.exec(
            select(func.count()).select_from(Market).where(filters)
        ).one()
        statement = (
            select(Market)
            .where(filters)
            .order_by(
                col(Market.taxonomy),
                col(Market.level),
                col(Market.name),
                col(Market.source_code),
            )
            .offset(skip)
            .limit(limit)
        )
        return list(self.session.exec(statement).all()), count
