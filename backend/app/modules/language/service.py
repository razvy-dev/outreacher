from sqlmodel import Session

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
