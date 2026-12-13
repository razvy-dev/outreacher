import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlmodel import Session

from app.core.exceptions import AppError
from app.infrastructure.research import openai_web_search
from app.infrastructure.research.public_web import PublicPage
from app.infrastructure.research.wikipedia import (
    ADAPTER_VERSION,
    WikipediaClient,
    canonicalize_payload,
)
from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization
from app.modules.organization.repository import OrganizationRepository
from app.modules.research.enums import SourceStatus, SourceType
from app.modules.research.models import RawPayload, SourceRecord
from app.modules.research.repository import ResearchRepository
from app.modules.research.schemas import (
    SourceRecordDetail,
    SourceRecordsPublic,
    payload_to_public,
    source_to_public,
)
from app.modules.users.models import User

WIKIPEDIA_PUBLISHER = "Wikipedia"


def _get_datetime_utc() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _parse_provider_timestamp(timestamp: str | None) -> datetime | None:
    if not timestamp:
        return None
    try:
        return datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return None


class ResearchService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = ResearchRepository(session)
        self.organization_repository = OrganizationRepository(session)
        self.wikipedia = WikipediaClient()

    def persist_public_page(
        self,
        *,
        organization: Organization,
        page: PublicPage,
        category: str,
        country_code: str,
        source_role: Literal[
            "general",
            "competitor_creative",
            "customer_review",
            "product_documentation",
            "audience_research",
        ],
        paid_organic: Literal["paid", "organic", "unknown"] = "unknown",
        publisher_verified: bool = False,
        request_metadata: dict[str, str] | None = None,
        ttl_hours: int = 24,
    ) -> SourceRecord:
        """Persist bounded public acquisition output and immutable payload history."""
        if organization.deletion_state != DeletionState.ACTIVE:
            raise AppError(
                409, "organization_not_active", "The organization is not active."
            )
        _, content_hash = canonicalize_payload(page.payload)
        record = self.repository.get_public_source_for_scope(
            organization_id=organization.id,
            url=page.url,
            research_target_country_code=country_code.upper(),
        )
        now = _get_datetime_utc()
        if record is None:
            record = SourceRecord(
                organization_id=organization.id,
                source_type=SourceType.PUBLIC_WEB,
                url=page.url,
                external_key=page.url[:512],
                title=page.title[:512],
                publisher=page.publisher[:255],
                language_tag=(page.language_tag or "und")[:8],
            )
        payload = (
            self.repository.get_payload(record.latest_payload_id)
            if record.latest_payload_id is not None
            else None
        )
        is_fresh = (
            payload is not None
            and record.retrieved_at is not None
            and (now - _as_utc(record.retrieved_at)).total_seconds() < ttl_hours * 3600
        )
        record.title = page.title[:512]
        record.publisher = page.publisher[:255]
        record.language_tag = (page.language_tag or "und")[:8]
        published_at = _parse_provider_timestamp(page.published_at)
        if published_at is not None:
            record.published_at = published_at
        existing_scope = (
            record.applicability if isinstance(record.applicability, dict) else {}
        )
        areas = existing_scope.get("research_areas", [])
        if not isinstance(areas, list):
            areas = []
        areas = sorted({str(item) for item in areas} | {category[:64]})
        record.category = category[:255]
        record.country_code = None
        record.research_target_country_code = country_code.upper()
        record.publisher_verified = record.publisher_verified or publisher_verified
        role_priority = {
            "general": 0,
            "audience_research": 1,
            "customer_review": 1,
            "product_documentation": 2,
            "competitor_creative": 3,
        }
        if role_priority[source_role] >= role_priority.get(record.source_role, 0):
            record.source_role = source_role
        record.access_status = "fetched"
        if paid_organic != "unknown" or record.paid_organic == "unknown":
            record.paid_organic = paid_organic
        record.applicability = {
            "research_target_country": country_code.upper(),
            "country_applicability": "unverified",
            "language_tag": record.language_tag,
            "research_areas": areas,
        }
        record.status = SourceStatus.FETCHED
        if not is_fresh or record.content_hash != content_hash:
            raw_payload = RawPayload(
                source_id=record.id,
                request_params=request_metadata or {},
                adapter_version="public-web-v1",
                content_type=page.content_type,
                content=page.payload,
                content_hash=content_hash,
                excerpt=page.excerpt[:4000],
                retrieved_at=now,
            )
            self.repository.add_payload(raw_payload)
            record.content_hash = content_hash
            record.retrieved_at = now
            record.latest_payload_id = raw_payload.id
        self.session.add(record)
        self.session.commit()
        self.session.refresh(record)
        return record

    def get_fresh_public_page(
        self,
        *,
        organization: Organization,
        url: str,
        country_code: str,
        ttl_hours: int = 24,
    ) -> PublicPage | None:
        """Return a saved public page only while its validated payload is fresh."""
        record = self.repository.get_public_source_for_scope(
            organization_id=organization.id,
            url=url,
            research_target_country_code=country_code.upper(),
        )
        if (
            record is None
            or record.source_type != SourceType.PUBLIC_WEB
            or record.status != SourceStatus.FETCHED
            or record.retrieved_at is None
            or record.latest_payload_id is None
        ):
            return None
        retrieved_at = _as_utc(record.retrieved_at)
        if (_get_datetime_utc() - retrieved_at).total_seconds() >= ttl_hours * 3600:
            return None
        payload = self.repository.get_payload(record.latest_payload_id)
        if payload is None or payload.source_id != record.id:
            return None
        return PublicPage(
            record.url,
            record.title,
            record.publisher,
            record.language_tag,
            payload.content_type,
            payload.excerpt or "",
            payload.content,
            str(payload.content.get("published_at") or "") or None,
        )

    def _get_organization(
        self, organization_id: uuid.UUID, current_user: User
    ) -> Organization:
        organization = self.organization_repository.get_for_user(
            organization_id, current_user.id
        )
        if organization is None:
            raise AppError(404, "organization_not_found", "Organization not found.")
        self.session.refresh(organization)
        if organization.user_id != current_user.id:
            raise AppError(404, "organization_not_found", "Organization not found.")
        if organization.deletion_state != DeletionState.ACTIVE:
            raise AppError(
                409, "organization_not_active", "The organization is not active."
            )
        return organization

    def _require_source(
        self, organization: Organization, source_id: uuid.UUID
    ) -> SourceRecord:
        record = self.repository.get_source(source_id)
        if record is None or record.organization_id != organization.id:
            raise AppError(404, "source_not_found", "Source record not found.")
        return record

    async def search_wikipedia(
        self,
        *,
        current_user: User,
        organization_id: uuid.UUID,
        query: str,
        language_tag: str,
        limit: int,
    ) -> SourceRecordsPublic:
        organization = self._get_organization(organization_id, current_user)
        hits = await self.wikipedia.search(
            language_tag=language_tag, query=query.strip(), limit=limit
        )
        records: list[SourceRecord] = []
        for hit in hits:
            url = (
                f"https://{language_tag.strip().lower()}.wikipedia.org"
                f"/wiki/{hit.key.replace(' ', '_')}"
            )
            record = self.repository.get_source_by_url(
                organization_id=organization.id, url=url
            )
            if record is None:
                record = SourceRecord(
                    organization_id=organization.id,
                    source_type=SourceType.WIKIPEDIA,
                    url=url,
                    external_key=hit.key,
                    title=hit.title,
                    publisher=WIKIPEDIA_PUBLISHER,
                    language_tag=language_tag.strip().lower(),
                    description=hit.description,
                    status=SourceStatus.FOUND,
                )
                self.repository.add_source(record)
            records.append(record)
        self.session.commit()
        return SourceRecordsPublic(
            data=[source_to_public(record) for record in records], count=len(records)
        )

    async def fetch_source(
        self, *, current_user: User, organization_id: uuid.UUID, source_id: uuid.UUID
    ) -> SourceRecordDetail:
        organization = self._get_organization(organization_id, current_user)
        record = self._require_source(organization, source_id)
        if record.source_type != SourceType.WIKIPEDIA:
            raise AppError(
                422, "unsupported_source_type", "This source type cannot be fetched."
            )
        try:
            summary, payload = await self.wikipedia.fetch_summary(
                language_tag=record.language_tag, key=record.external_key
            )
        except AppError as error:
            if error.status_code == 404:
                record.status = SourceStatus.UNAVAILABLE
                record.updated_at = _get_datetime_utc()
                self.session.add(record)
                self.session.commit()
            raise
        _, content_hash = canonicalize_payload(payload)
        raw_payload = RawPayload(
            source_id=record.id,
            request_params={
                "language_tag": record.language_tag,
                "key": record.external_key,
            },
            adapter_version=ADAPTER_VERSION,
            content_type="application/json",
            content=payload,
            content_hash=content_hash,
            excerpt=summary.extract or None,
            retrieved_at=_get_datetime_utc(),
        )
        self.repository.add_payload(raw_payload)
        record.title = summary.title
        record.url = summary.canonical_url
        record.external_key = summary.key
        record.description = summary.description
        record.published_at = _parse_provider_timestamp(summary.timestamp)
        record.retrieved_at = raw_payload.retrieved_at
        record.content_hash = content_hash
        record.status = SourceStatus.FETCHED
        record.latest_payload_id = raw_payload.id
        record.updated_at = _get_datetime_utc()
        self.session.add(record)
        self.session.commit()
        self.session.refresh(raw_payload)
        detail = SourceRecordDetail(**source_to_public(record).model_dump())
        detail.latest_payload = payload_to_public(raw_payload)
        return detail

    def list_sources(
        self,
        *,
        current_user: User,
        organization_id: uuid.UUID,
        skip: int,
        limit: int,
        status: SourceStatus | None,
    ) -> SourceRecordsPublic:
        organization = self._get_organization(organization_id, current_user)
        records, count = self.repository.list_sources(
            organization_id=organization.id,
            skip=skip,
            limit=limit,
            status=status,
        )
        return SourceRecordsPublic(
            data=[source_to_public(record) for record in records], count=count
        )

    def get_source(
        self, *, current_user: User, organization_id: uuid.UUID, source_id: uuid.UUID
    ) -> SourceRecordDetail:
        organization = self._get_organization(organization_id, current_user)
        record = self._require_source(organization, source_id)
        detail = SourceRecordDetail(**source_to_public(record).model_dump())
        if record.latest_payload_id is not None:
            payload = self.repository.get_payload(record.latest_payload_id)
            if payload is not None and payload.source_id == record.id:
                detail.latest_payload = payload_to_public(payload)
        return detail

    def record_web_citations(
        self,
        *,
        current_user: User,
        organization_id: uuid.UUID,
        result: openai_web_search.WebSearchResult,
    ) -> list[SourceRecord]:
        """Persist cited web pages as fetched sources with an immutable payload.

        Each citation becomes (or re-points) one organization-private
        ``source_record`` keyed by canonical URL; the cited passage, query,
        provider/model and retrieval time are stored in ``raw_payload``.
        """
        organization = self._get_organization(organization_id, current_user)
        request = result.request
        records: list[SourceRecord] = []
        for citation in result.citations:
            record = self.repository.get_source_by_url(
                organization_id=organization.id, url=citation.url
            )
            if record is None:
                record = SourceRecord(
                    organization_id=organization.id,
                    source_type=SourceType.WEB,
                    url=citation.url,
                    external_key=citation.content_hash,
                    title=citation.title,
                    publisher=citation.publisher,
                    language_tag=request.language_code or "und",
                    country_code=request.country_code,
                    category=request.area,
                    status=SourceStatus.FOUND,
                )
                self.repository.add_source(record)
            raw_payload = RawPayload(
                source_id=record.id,
                request_params={
                    "area": request.area,
                    "query": request.query,
                    "country_code": request.country_code,
                    "provider": openai_web_search.PROVIDER,
                    "model": result.model,
                },
                adapter_version=openai_web_search.ADAPTER_VERSION,
                content_type="application/json",
                content={
                    "url": citation.url,
                    "title": citation.title,
                    "excerpt": citation.excerpt,
                    "years": list(citation.years),
                    "answer_hash": result.raw_answer_hash,
                },
                content_hash=citation.content_hash,
                excerpt=citation.excerpt,
                retrieved_at=result.retrieved_at,
            )
            self.repository.add_payload(raw_payload)
            record.retrieved_at = result.retrieved_at
            record.content_hash = citation.content_hash
            record.status = SourceStatus.FETCHED
            record.latest_payload_id = raw_payload.id
            record.updated_at = _get_datetime_utc()
            self.session.add(record)
            records.append(record)
        self.session.commit()
        for record in records:
            self.session.refresh(record)
        return records
