from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.language.models import Language
from app.modules.language.repository import LanguageRepository


class LanguageService:
    def __init__(self, session: Session) -> None:
        self.repository = LanguageRepository(session)

    def list_languages(self, *, skip: int, limit: int) -> tuple[list[Language], int]:
        return self.repository.list_languages(skip=skip, limit=limit)

    def search_languages(
        self, *, query: str, skip: int, limit: int
    ) -> tuple[list[Language], int]:
        return self.repository.search_languages(
            query=query.strip(), skip=skip, limit=limit
        )

    def get_by_iso639_3(self, iso639_3: str) -> Language | None:
        return self.repository.get_by_iso639_3(iso639_3)

    def get_first_for_country(self, alpha2_code: str) -> Language | None:
        return self.repository.get_first_for_country(alpha2_code)

    def require_exists(self, glottocode: str) -> None:
        if not self.repository.exists(glottocode):
            raise AppError(
                422, "invalid_language", "The selected language does not exist."
            )

    def lookup(self, codes: list[str]) -> list[Language]:
        return self.repository.get_by_codes(codes)
