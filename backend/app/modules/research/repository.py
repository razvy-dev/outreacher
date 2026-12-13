import uuid

from sqlmodel import Session, col, func, select

from app.modules.research.enums import SourceStatus, SourceType
from app.modules.research.models import RawPayload, SourceRecord


class ResearchRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_source(self, source_id: uuid.UUID) -> SourceRecord | None:
        return self.session.get(SourceRecord, source_id)

    def get_source_by_url(
        self, *, organization_id: uuid.UUID | None, url: str
    ) -> SourceRecord | None:
        statement = select(SourceRecord).where(
            col(SourceRecord.url) == url,
            col(SourceRecord.organization_id) == organization_id,
        )
        return self.session.exec(statement).first()

    def get_public_source_for_scope(
        self,
        *,
        organization_id: uuid.UUID,
        url: str,
        research_target_country_code: str,
    ) -> SourceRecord | None:
        statement = select(SourceRecord).where(
            col(SourceRecord.organization_id) == organization_id,
            col(SourceRecord.source_type) == SourceType.PUBLIC_WEB,
            col(SourceRecord.url) == url,
            col(SourceRecord.research_target_country_code)
            == research_target_country_code,
        )
        return self.session.exec(statement).first()

    def list_sources(
        self,
        *,
        organization_id: uuid.UUID,
        skip: int,
        limit: int,
        status: SourceStatus | None,
    ) -> tuple[list[SourceRecord], int]:
        filters = col(SourceRecord.organization_id) == organization_id
        if status is not None:
            filters = filters & (col(SourceRecord.status) == status)
        count = self.session.exec(
            select(func.count()).select_from(SourceRecord).where(filters)
        ).one()
        statement = (
            select(SourceRecord)
            .where(filters)
            .order_by(col(SourceRecord.created_at).desc(), col(SourceRecord.id))
            .offset(skip)
            .limit(limit)
        )
        return list(self.session.exec(statement).all()), count

    def get_payload(self, payload_id: uuid.UUID) -> RawPayload | None:
        return self.session.get(RawPayload, payload_id)

    def list_payloads(self, source_id: uuid.UUID) -> list[RawPayload]:
        statement = (
            select(RawPayload)
            .where(col(RawPayload.source_id) == source_id)
            .order_by(col(RawPayload.created_at).desc(), col(RawPayload.id))
        )
        return list(self.session.exec(statement).all())

    def add_source(self, source: SourceRecord) -> SourceRecord:
        self.session.add(source)
        self.session.flush()
        return source

    def add_payload(self, payload: RawPayload) -> RawPayload:
        self.session.add(payload)
        self.session.flush()
        return payload
