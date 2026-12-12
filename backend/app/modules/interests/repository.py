import uuid

from sqlmodel import Session, col, func, select

from app.modules.interests.models import (
    InterestEntity,
    InterestRoleVersion,
    InterestTerm,
)


class InterestsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def count_roles(self) -> int:
        return self.session.exec(
            select(func.count()).select_from(InterestRoleVersion)
        ).one()

    def get_entity(self, entity_id: uuid.UUID) -> InterestEntity | None:
        return self.session.get(InterestEntity, entity_id)

    def get_role(
        self, *, entity_id: uuid.UUID, country_code: str
    ) -> InterestRoleVersion | None:
        statement = select(InterestRoleVersion).where(
            col(InterestRoleVersion.entity_id) == entity_id,
            col(InterestRoleVersion.country_code) == country_code,
        )
        return self.session.exec(statement).first()

    def get_entity_terms(
        self, *, entity_id: uuid.UUID, country_code: str | None = None
    ) -> list[InterestTerm]:
        filters = col(InterestTerm.entity_id) == entity_id
        if country_code is not None:
            filters = filters & (col(InterestTerm.country_code) == country_code)
        statement = select(InterestTerm).where(filters)
        return list(self.session.exec(statement).all())

    def list_roles_pending_embedding(
        self, *, embedding_model: str
    ) -> list[InterestRoleVersion]:
        statement = select(InterestRoleVersion).where(
            (col(InterestRoleVersion.embedding) == None)  # noqa: E711
            | (col(InterestRoleVersion.embedding_model) != embedding_model)
        )
        return list(self.session.exec(statement).all())

    def list_roles_for_country(
        self, *, country_code: str
    ) -> list[tuple[InterestRoleVersion, InterestEntity]]:
        statement = (
            select(InterestRoleVersion, InterestEntity)
            .where(col(InterestRoleVersion.country_code) == country_code)
            .join(
                InterestEntity,
                col(InterestRoleVersion.entity_id) == col(InterestEntity.id),
            )
        )
        return list(self.session.exec(statement).all())

    def add(self, instance: InterestEntity | InterestRoleVersion) -> None:
        self.session.add(instance)
