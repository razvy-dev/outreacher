from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.country.default_language import COUNTRY_PRIMARY_ISO639_3
from app.modules.country.models import Country
from app.modules.country.repository import CountryRepository
from app.modules.language.models import Language
from app.modules.language.service import LanguageService


class CountryService:
    def __init__(self, session: Session) -> None:
        self.repository = CountryRepository(session)
        self.language_service = LanguageService(session)

    def list_countries(self, *, skip: int, limit: int) -> tuple[list[Country], int]:
        return self.repository.list_countries(skip=skip, limit=limit)

    def search_countries(
        self, *, query: str, skip: int, limit: int
    ) -> tuple[list[Country], int]:
        return self.repository.search_countries(
            query=query.strip(), skip=skip, limit=limit
        )

    def get_default_language(self, alpha2_code: str) -> Language | None:
        code = alpha2_code.strip().upper()
        if not self.repository.exists(code):
            raise AppError(404, "country_not_found", "Country not found.")
        iso639_3 = COUNTRY_PRIMARY_ISO639_3.get(code)
        if iso639_3 is not None:
            language = self.language_service.get_by_iso639_3(iso639_3)
            if language is not None:
                return language
        return self.language_service.get_first_for_country(code)

    def require_exists(self, alpha2_code: str) -> None:
        if not self.repository.exists(alpha2_code):
            raise AppError(
                422, "invalid_country", "The selected country does not exist."
            )

    def lookup(self, codes: list[str]) -> list[Country]:
        return self.repository.get_by_codes(codes)
