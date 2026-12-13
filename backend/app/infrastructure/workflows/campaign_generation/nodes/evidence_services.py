"""Bounded domain/provider adapters used by campaign evidence nodes N05–N07."""

from __future__ import annotations

import re
from typing import Literal
from uuid import UUID

from sqlmodel import Session

from app.core.config import settings
from app.core.exceptions import AppError
from app.infrastructure.ai.messages import ChatConfig, Message, build_client
from app.infrastructure.ai.prompts.document import PromptDocument
from app.infrastructure.research import openai_web_search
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
from app.modules.country.models import Country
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
# Web search can cite public pages for these areas. It cannot see paid ad
# creatives, so creative_conventions is never researched here, and platform
# policy belongs to N11's official placement dataset.
_WEB_SEARCH_AREAS: tuple[ResearchArea, ...] = (
    "offer_fit",
    "competitors",
    "audience",
    "consumer_psychology",
    "interests",
)
# Price/market facts must be dated in the current year to count.
_WEB_RECENCY_AREAS: frozenset[ResearchArea] = frozenset({"offer_fit", "competitors"})
_STOPWORDS = frozenset(
    "about after among and are audience best for from how into market most "
    "near over price prices the their this ticket tickets what when where which "
    "who with year young adults people popular local consumer consumers".split()
)


def _category_terms(queries: list[str], excluded: set[str]) -> tuple[str, ...]:
    """Terms shared by at least two planned queries: the product category."""
    counts: dict[str, int] = {}
    for query in queries:
        seen = {
            token
            for token in re.findall(r"[a-z][a-z\-]{3,}", query.lower())
            if token not in _STOPWORDS
            and not any(token[:5] == item[:5] for item in excluded)
        }
        for token in seen:
            counts[token] = counts.get(token, 0) + 1
    ranked = sorted(
        (token for token, count in counts.items() if count >= 2),
        key=lambda token: (-counts[token], token),
    )
    return tuple(ranked[:6])


class CampaignEvidenceServiceAdapter:
    """Adapts organization RAG, the configured LLM, and permitted Wikipedia research."""

    def __init__(
        self,
        session: Session,
        *,
        web_search: openai_web_search.OpenAIWebSearchClient | None = None,
        enable_web_search: bool = True,
    ) -> None:
        self.session = session
        self.knowledge = OrganizationKnowledgeService(session)
        self.research = ResearchService(session)
        self._web_search = web_search
        self._enable_web_search = enable_web_search

    def _web_client(self) -> openai_web_search.OpenAIWebSearchClient | None:
        if not self._enable_web_search:
            return None
        if self._web_search is None:
            try:
                self._web_search = openai_web_search.OpenAIWebSearchClient()
            except AppError:
                return None
        return self._web_search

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
        warnings: list[str] = []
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
        web_input_tokens = 0
        web_output_tokens = 0
        web_calls = 0
        web_model: str | None = None
        web_client = self._web_client()
        web_areas: set[ResearchArea] = set()
        if web_client is None:
            warnings.append(
                "Web-search research provider is not configured; only Wikipedia was used."
            )
        else:
            country = self.session.get(Country, request.target_country_code)
            country_name = country.name if country else request.target_country_code
            excluded = set(re.findall(r"[a-z][a-z\-]{3,}", country_name.lower()))
            terms = _category_terms([query for _, query in plan_queries], excluded)
            area_query = {
                item.area: item.query
                for item in request.plan.required_areas
                if item.query is not None
            }
            budget = min(request.remaining_queries, openai_web_search.MAX_CALLS_PER_RUN)
            web_plan = [
                (
                    area,
                    openai_web_search.WebSearchRequest(
                        area=area,
                        query=area_query[area],
                        country_code=request.target_country_code,
                        country_name=country_name,
                        language_code=request.target_language_code,
                        category_terms=terms,
                        require_current_year=area in _WEB_RECENCY_AREAS,
                    ),
                )
                for area in _WEB_SEARCH_AREAS
                if area in area_query
            ][:budget]
            outcomes = await web_client.search_many([item for _, item in web_plan])
            for (area, web_request), outcome in zip(web_plan, outcomes, strict=False):
                query_count += 1
                web_calls += 1
                web_areas.add(area)
                if isinstance(outcome, AppError):
                    unavailable_areas.add(area)
                    failures.append(
                        ResearchAccessFailure(
                            area=area,
                            query=web_request.query,
                            code=outcome.code,
                            message="The web-search research provider failed.",
                        )
                    )
                    continue
                web_model = outcome.model
                web_input_tokens += outcome.input_tokens
                web_output_tokens += outcome.output_tokens
                if outcome.dropped:
                    warnings.append(
                        f"Web search ({area}) dropped citations: "
                        + ", ".join(
                            f"{reason}={count}"
                            for reason, count in sorted(outcome.dropped.items())
                        )
                    )
                room = request.remaining_fetches - len(sources_by_id)
                if room <= 0:
                    break
                trimmed = openai_web_search.WebSearchResult(
                    **{**outcome.__dict__, "citations": outcome.citations[:room]}
                )
                records = self.research.record_web_citations(
                    current_user=owner,
                    organization_id=request.organization_id,
                    result=trimmed,
                )
                for record, citation in zip(records, trimmed.citations, strict=True):
                    area_ids[area].append(record.id)
                    if record.id in sources_by_id:
                        continue
                    sources_by_id[record.id] = RetrievedSource(
                        source_record_id=record.id,
                        area=area,
                        url=record.url,
                        title=record.title,
                        publisher=record.publisher,
                        language_tag=record.language_tag,
                        country_code=request.target_country_code,
                        published_at=None,
                        retrieved_at=outcome.retrieved_at.isoformat(),
                        content_hash=citation.content_hash,
                        status="fetched",
                        excerpt=citation.excerpt,
                        dedupe_key=citation.content_hash,
                    )
        # Persisted web citations count against the run's fetch budget.
        fetch_count = len(sources_by_id)
        wiki_budget = request.remaining_queries - query_count
        wiki_queries = [
            (area, query)
            for area, query in plan_queries
            if area not in _WIKIPEDIA_UNSUITABLE_AREAS
            and not (
                area in web_areas
                and any(
                    item.area == area and item.query == query
                    for item in request.plan.required_areas
                )
            )
        ]
        for area, query in wiki_queries[: max(wiki_budget, 0)]:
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
            status: Literal["available", "unknown", "unavailable"]
            ids = list(dict.fromkeys(area_ids[area]))
            fetched_ids = [
                source_id
                for source_id in ids
                if sources_by_id[source_id].status == "fetched"
            ]
            web_ids = [
                source_id
                for source_id in fetched_ids
                if sources_by_id[source_id].country_code == request.target_country_code
            ]
            if web_ids:
                status = "available"
                reason = (
                    "Cited, country-scoped web sources were retrieved and persisted."
                )
            elif area == "creative_conventions":
                status = "unknown"
                reason = "Web search cannot see paid ad creatives; no accessible creative was cited, so creative conventions are unknown."
            elif area in _WIKIPEDIA_UNSUITABLE_AREAS and area not in web_areas:
                status = "unknown"
                reason = "No permitted provider covers this area; official placement policy is verified by N11."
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
            warnings.append("No research requests were made.")
        if fetch_count >= request.remaining_fetches:
            warnings.append("Research stopped at the remaining fetch budget.")
        return MarketEvidenceResult(
            areas=area_results,
            sources=list(sources_by_id.values()),
            access_failures=failures,
            warnings=warnings,
            metadata=EvidenceExecutionMetadata(
                service_version=(
                    f"{openai_web_search.ADAPTER_VERSION}+wikipedia-research-v1"
                    if web_calls
                    else "wikipedia-research-v1"
                ),
                provider="openai+wikipedia" if web_calls else "wikipedia",
                model_version=(
                    f"{web_model or settings.AI_MODEL}+wikipedia-rest-v1"
                    if web_calls
                    else "wikipedia-rest-v1"
                ),
                input_tokens=web_input_tokens,
                output_tokens=web_output_tokens,
                queries=query_count,
                fetches=fetch_count,
                model_calls=web_calls,
            ),
        )
