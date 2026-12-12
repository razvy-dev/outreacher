from sqlmodel import Session

from app.modules.industry.models import Industry
from app.modules.industry.repository import IndustryRepository


class IndustryService:
    def __init__(self, session: Session) -> None:
        self.repository = IndustryRepository(session)

    def list_industries(self, *, skip: int, limit: int) -> tuple[list[Industry], int]:
        return self.repository.list_industries(skip=skip, limit=limit)

    def search_industries(
        self, *, query: str, skip: int, limit: int
    ) -> tuple[list[Industry], int]:
        return self.repository.search_industries(
            query=query.strip(), skip=skip, limit=limit
        )
