"""Bounded domain/provider adapters used by campaign evidence nodes N05–N07."""

from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from app.core.config import settings
from app.core.exceptions import AppError
from app.infrastructure.ai.messages import ChatConfig, Message, build_client
from app.infrastructure.ai.prompts.document import PromptDocument
from app.infrastructure.workflows.campaign_generation.nodes.evidence_contracts import (
    REQUIRED_RESEARCH_AREAS,
    EvidenceExecutionMetadata,
    KnowledgeAreaResult,
    KnowledgeCitation,
    KnowledgeRetrievalInput,
    KnowledgeRetrievalResult,
    MarketEvidenceResult,
    MarketResearchAreaResult,
    MarketResearchInput,
    ResearchAccessFailure,
    ResearchArea,
    ResearchPlanInput,
    ResearchPlanResult,
    RetrievedSource,
)
from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization
from app.modules.organization_knowledge.schemas import OrganizationKnowledgeQuestion
from app.modules.organization_knowledge.service import OrganizationKnowledgeService
from app.modules.research.enums import SourceStatus
from app.modules.research.service import ResearchService
from app.modules.users.models import User

_WIKIPEDIA_UNSUITABLE_AREAS: frozenset[ResearchArea] = frozenset(
    {"competitors", "creative_conventions", "platform_policy"}
)


class CampaignEvidenceServiceAdapter:
    """Adapts organization RAG, the configured LLM, and permitted Wikipedia research."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.knowledge = OrganizationKnowledgeService(session)
        self.research = ResearchService(session)

    def _active_owner(self, organization_id: UUID) -> tuple[Organization, User]:
        organization = self.session.get(Organization, organization_id)
        if organization is None or organization.deletion_state != DeletionState.ACTIVE:
            raise AppError(404, "organization_not_found", "Organization not found.")
        owner = self.session.get(User, organization.user_id)
        if owner is None or not owner.is_active:
            raise AppError(404, "organization_not_found", "Organization not found.")
        return organization, owner

    async def retrieve_org_knowledge(
        self, request: KnowledgeRetrievalInput
    ) -> KnowledgeRetrievalResult:
        _organization, owner = self._active_owner(request.organization_id)
        areas: list[KnowledgeAreaResult] = []
        warnings: list[str] = []
        revisions: set[int] = set()
        stale = False
        stale_excluded = 0
        model_call_count = 0
        for requested in request.questions:
            if len(areas) >= request.remaining_model_calls:
                break
            try:
                result = await self.knowledge.search(
                    request.organization_id,
                    OrganizationKnowledgeQuestion(
                        question=requested.question,
                        top_k=requested.top_k,
                    ),
                    owner,
                )
            except AppError as exc:
                if exc.code != "knowledge_index_missing":
                    raise
                stale = True
                warnings.append("Organization knowledge index is missing.")
                areas.append(KnowledgeAreaResult(key=requested.key))
                continue
            revisions.add(result.index_revision)
            model_call_count += 1
            stale = stale or result.index_stale
            stale_excluded += result.stale_sources_excluded
            areas.append(
                KnowledgeAreaResult(
                    key=requested.key,
                    citations=[
                        KnowledgeCitation(
                            passage_id=citation.passage_id,
                            source_kind=citation.source_kind,
                            source_id=citation.source_id,
                            source_title=citation.source_title,
                            locator=citation.locator,
                            excerpt=citation.excerpt[:1200],
                            score=max(0.0, min(1.0, citation.score)),
                        )
                        for citation in result.citations[: requested.top_k]
                    ],
                )
            )
        if len(revisions) > 1:
            stale = True
            warnings.append("Organization knowledge index changed during retrieval.")
        if len(areas) < len(request.questions):
            warnings.append(
                "Knowledge retrieval stopped at the remaining model-call budget."
            )
        return KnowledgeRetrievalResult(
            organization_id=request.organization_id,
            index_revision=max(revisions, default=0),
            index_stale=stale,
            stale_sources_excluded=stale_excluded,
            areas=areas,
            warnings=warnings,
            metadata=EvidenceExecutionMetadata(
                service_version="organization-knowledge-search-v1",
                provider="openai",
                model_version=settings.OPENAI_EMBEDDING_MODEL,
                queries=len(areas),
                model_calls=model_call_count,
            ),
        )

    async def plan_research(
        self, request: ResearchPlanInput, prompt: PromptDocument
    ) -> ResearchPlanResult:
        api_key = {
            "openai": settings.OPENAI_API_KEY,
            "anthropic": settings.ANTHROPIC_API_KEY,
            "gemini": settings.GEMINI_API_KEY,
        }.get(settings.AI_PROVIDER)
        if api_key is None or not api_key.get_secret_value():
            raise AppError(
                503, "chat_provider_not_configured", "Research planning is unavailable."
            )
        client = build_client(settings.AI_PROVIDER, api_key.get_secret_value())
        try:
            response = await client.chat(
                [Message(role="user", content=request.model_dump_json())],
                system=prompt.content,
                config=ChatConfig(
                    model=settings.AI_MODEL,
                    temperature=0.1,
                    max_tokens=12000,
                    timeout_s=120,
                    max_retries=0,
                    max_json_retries=0,
                ),
                response_model=ResearchPlanResult,
            )
        finally:
            await client.aclose()
        if response.error is not None or not isinstance(response.parsed, dict):
            raise AppError(
                502,
                "research_plan_provider_error",
                "Research planning could not produce a valid plan.",
            )
        try:
            result = ResearchPlanResult.model_validate(response.parsed)
        except Exception:
            raise AppError(
                502,
                "research_plan_invalid_response",
                "Research planning returned an invalid result.",
            ) from None
        return result.model_copy(
            update={
                "metadata": EvidenceExecutionMetadata(
                    service_version="campaign-research-planner-v1",
                    provider=settings.AI_PROVIDER,
                    model_version=settings.AI_MODEL,
                    input_tokens=response.usage.input_tokens,
                    output_tokens=response.usage.output_tokens,
                    model_calls=1,
                )
            }
        )

    async def research_market_evidence(
        self, request: MarketResearchInput
    ) -> MarketEvidenceResult:
        _organization, owner = self._active_owner(request.organization_id)
        warnings = [
            "Wikipedia is the only currently configured permitted research provider."
        ]
        if request.target_language_code is None:
            return MarketEvidenceResult(
                areas=[
                    MarketResearchAreaResult(
                        area=area,
                        status="unknown",
                        reason="Target language has not been explicitly selected.",
                    )
                    for area in REQUIRED_RESEARCH_AREAS
                ],
                warnings=warnings,
                metadata=EvidenceExecutionMetadata(
                    service_version="wikipedia-research-v1", provider="wikipedia"
                ),
            )

        area_ids: dict[ResearchArea, list[UUID]] = {
            area: [] for area in REQUIRED_RESEARCH_AREAS
        }
        sources_by_id: dict[UUID, RetrievedSource] = {}
        failures: list[ResearchAccessFailure] = []
        unavailable_areas: set[ResearchArea] = set()
        query_count = 0
        fetch_count = 0
        plan_queries: list[tuple[ResearchArea, str]] = [
            (item.area, item.query)
            for item in request.plan.required_areas
            if item.query is not None
        ]
        plan_queries.extend(
            (item.area, item.query) for item in request.plan.gap_followups
        )
        for area, query in plan_queries[: request.remaining_queries]:
            if area in _WIKIPEDIA_UNSUITABLE_AREAS:
                continue
            if fetch_count >= request.remaining_fetches:
                break
            query_count += 1
            try:
                found = await self.research.search_wikipedia(
                    current_user=owner,
                    organization_id=request.organization_id,
                    query=query,
                    language_tag=request.target_language_code,
                    limit=min(3, request.remaining_fetches - fetch_count),
                )
            except AppError as exc:
                if exc.code in {"organization_not_found", "organization_not_active"}:
                    raise
                unavailable_areas.add(area)
                failures.append(
                    ResearchAccessFailure(
                        area=area,
                        query=query,
                        code=exc.code,
                        message="The configured research source could not be reached.",
                    )
                )
                continue
            for found_source in found.data:
                if (
                    found_source.status != SourceStatus.FETCHED
                    and fetch_count >= request.remaining_fetches
                ):
                    break
                if found_source.id in sources_by_id:
                    area_ids[area].append(found_source.id)
                    continue
                try:
                    if found_source.status == SourceStatus.FETCHED:
                        fetched = self.research.get_source(
                            current_user=owner,
                            organization_id=request.organization_id,
                            source_id=found_source.id,
                        )
                    else:
                        fetch_count += 1
                        fetched = await self.research.fetch_source(
                            current_user=owner,
                            organization_id=request.organization_id,
                            source_id=found_source.id,
                        )
                except AppError as exc:
                    if exc.code in {
                        "organization_not_found",
                        "organization_not_active",
                    }:
                        raise
                    unavailable_areas.add(area)
                    failures.append(
                        ResearchAccessFailure(
                            area=area,
                            query=query,
                            source_record_id=found_source.id,
                            code=exc.code,
                            message="The discovered source could not be fetched.",
                        )
                    )
                    sources_by_id[found_source.id] = RetrievedSource(
                        source_record_id=found_source.id,
                        area=area,
                        url=found_source.url,
                        title=found_source.title,
                        publisher=found_source.publisher,
                        language_tag=found_source.language_tag,
                        country_code=found_source.country_code,
                        published_at=(
                            found_source.published_at.isoformat()
                            if found_source.published_at is not None
                            else None
                        ),
                        status="unavailable",
                        dedupe_key=str(found_source.id),
                    )
                    area_ids[area].append(found_source.id)
                    continue
                latest = fetched.latest_payload
                source = RetrievedSource(
                    source_record_id=fetched.id,
                    area=area,
                    url=fetched.url,
                    title=fetched.title,
                    publisher=fetched.publisher,
                    language_tag=fetched.language_tag,
                    country_code=fetched.country_code,
                    published_at=(
                        fetched.published_at.isoformat()
                        if fetched.published_at is not None
                        else None
                    ),
                    retrieved_at=(
                        fetched.retrieved_at.isoformat()
                        if fetched.retrieved_at is not None
                        else None
                    ),
                    content_hash=fetched.content_hash,
                    status="fetched"
                    if fetched.status == SourceStatus.FETCHED
                    else "unavailable",
                    excerpt=latest.excerpt if latest else None,
                    dedupe_key=fetched.content_hash or str(fetched.id),
                )
                sources_by_id[fetched.id] = source
                area_ids[area].append(fetched.id)

        area_results: list[MarketResearchAreaResult] = []
        for area in REQUIRED_RESEARCH_AREAS:
            ids = list(dict.fromkeys(area_ids[area]))
            fetched_ids = [
                source_id
                for source_id in ids
                if sources_by_id[source_id].status == "fetched"
            ]
            if area in _WIKIPEDIA_UNSUITABLE_AREAS:
                status = "unknown"
                reason = "Wikipedia cannot verify paid creative examples or current platform policy; no suitable source provider is configured."
            elif fetched_ids:
                # Wikipedia source records are language-scoped and deliberately
                # carry no country_code. They are context, not country measures.
                status = "unknown"
                reason = "Retrieved Wikipedia pages are language proxies with no country scope; they are not target-country measurements."
            elif area in unavailable_areas:
                status = "unavailable"
                reason = "The configured source was unavailable for this research area."
            elif ids:
                status = "unavailable"
                reason = "The discovered source records could not be fetched."
            else:
                status = "unknown"
                reason = (
                    "The configured source returned no relevant country-scoped records."
                )
            area_results.append(
                MarketResearchAreaResult(
                    area=area,
                    status=status,
                    source_record_ids=ids,
                    reason=reason,
                )
            )
        if not query_count:
            warnings.append(
                "No Wikipedia requests were made for unsupported evidence categories."
            )
        if fetch_count >= request.remaining_fetches:
            warnings.append("Research stopped at the remaining fetch budget.")
        return MarketEvidenceResult(
            areas=area_results,
            sources=list(sources_by_id.values()),
            access_failures=failures,
            warnings=warnings,
            metadata=EvidenceExecutionMetadata(
                service_version="wikipedia-research-v1",
                provider="wikipedia",
                model_version="wikipedia-rest-v1",
                queries=query_count,
                fetches=fetch_count,
            ),
        )
