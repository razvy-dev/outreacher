from sqlmodel import Session

from app.core.exceptions import AppError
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

    def require_exists(self, alpha2_code: str) -> None:
        if not self.repository.exists(alpha2_code):
            raise AppError(422, "invalid_country", "The selected country does not exist.")

    def lookup(self, codes: list[str]) -> list[Country]:
        return self.repository.get_by_codes(codes)
