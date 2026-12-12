import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, update
from sqlmodel import Session, col, func, select

from app.modules.organization_knowledge.models import (
    OrganizationKnowledgeIndex,
    OrganizationKnowledgePassage,
)


class OrganizationKnowledgeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_index(
        self, organization_id: uuid.UUID
    ) -> OrganizationKnowledgeIndex | None:
        statement = (
            select(OrganizationKnowledgeIndex)
            .where(col(OrganizationKnowledgeIndex.organization_id) == organization_id)
            .execution_options(populate_existing=True)
        )
        return self.session.exec(statement).first()

    def claim_revision(self, organization_id: uuid.UUID) -> OrganizationKnowledgeIndex:
        statement = (
            select(OrganizationKnowledgeIndex)
            .where(col(OrganizationKnowledgeIndex.organization_id) == organization_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        index = self.session.exec(statement).first()
        if index is None:
            index = OrganizationKnowledgeIndex(organization_id=organization_id)
        index.revision += 1
        index.status = "processing"
        index.updated_at = datetime.now(UTC)
        self.session.add(index)
        self.session.commit()
        self.session.refresh(index)
        return index

    def list_passages(
        self, organization_id: uuid.UUID, limit: int
    ) -> list[OrganizationKnowledgePassage]:
        statement = (
            select(OrganizationKnowledgePassage)
            .where(col(OrganizationKnowledgePassage.organization_id) == organization_id)
            .order_by(col(OrganizationKnowledgePassage.id))
            .limit(limit)
        )
        return list(self.session.exec(statement).all())

    def get_passages_by_ids(
        self,
        organization_id: uuid.UUID,
        passage_ids: list[uuid.UUID],
    ) -> list[OrganizationKnowledgePassage]:
        if not passage_ids:
            return []
        statement = select(OrganizationKnowledgePassage).where(
            col(OrganizationKnowledgePassage.organization_id) == organization_id,
            col(OrganizationKnowledgePassage.id).in_(passage_ids),
        )
        return list(self.session.exec(statement).all())

    def count_sources(self, organization_id: uuid.UUID) -> int:
        statement = select(
            func.count(func.distinct(OrganizationKnowledgePassage.source_key))
        ).where(col(OrganizationKnowledgePassage.organization_id) == organization_id)
        return int(self.session.exec(statement).one())

    def count_passages(self, organization_id: uuid.UUID) -> int:
        statement = (
            select(func.count())
            .select_from(OrganizationKnowledgePassage)
            .where(col(OrganizationKnowledgePassage.organization_id) == organization_id)
        )
        return int(self.session.exec(statement).one())

    def save_index(self, index: OrganizationKnowledgeIndex) -> None:
        self.session.add(index)
        self.session.commit()
        self.session.refresh(index)

    def mark_failed_if_current(self, organization_id: uuid.UUID, revision: int) -> None:
        statement = (
            update(OrganizationKnowledgeIndex)
            .where(
                col(OrganizationKnowledgeIndex.organization_id) == organization_id,
                col(OrganizationKnowledgeIndex.revision) == revision,
            )
            .values(status="failed", updated_at=datetime.now(UTC))
        )
        self.session.exec(statement)
        self.session.commit()

    def publish(
        self,
        *,
        organization_id: uuid.UUID,
        revision: int,
        passages: list[OrganizationKnowledgePassage],
    ) -> bool:
        statement = (
            select(OrganizationKnowledgeIndex)
            .where(col(OrganizationKnowledgeIndex.organization_id) == organization_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        index = self.session.exec(statement).first()
        if index is None or index.revision != revision:
            self.session.rollback()
            return False
        self.session.exec(
            delete(OrganizationKnowledgePassage).where(
                col(OrganizationKnowledgePassage.organization_id) == organization_id
            )
        )
        self.session.add_all(passages)
        index.status = "ready"
        self.session.add(index)
        self.session.commit()
        return True

    def rollback(self) -> None:
        self.session.rollback()
