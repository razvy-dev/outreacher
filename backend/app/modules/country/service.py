from sqlmodel import Session

from app.modules.country.models import Country
from app.modules.country.repository import CountryRepository


class CountryService:
    def __init__(self, session: Session) -> None:
        self.repository = CountryRepository(session)

    def list_countries(self, *, skip: int, limit: int) -> tuple[list[Country], int]:
        return self.repository.list_countries(skip=skip, limit=limit)

    def search_countries(
        self, *, query: str, skip: int, limit: int
    ) -> tuple[list[Country], int]:
        return self.repository.search_countries(
            query=query.strip(), skip=skip, limit=limit
        )
