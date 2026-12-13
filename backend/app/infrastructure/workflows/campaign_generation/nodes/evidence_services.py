"""Bounded domain/provider adapters used by campaign evidence nodes N05–N07."""

from __future__ import annotations

import hashlib
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from sqlmodel import Session

from app.core.config import settings
from app.core.exceptions import AppError
from app.infrastructure.ai.messages import ChatConfig, Message, build_client
from app.infrastructure.ai.prompts.document import PromptDocument
from app.infrastructure.research.public_web import (
    PublicWebError,
    PublicWebResearchClient,
)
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
from app.modules.research.service import ResearchService
from app.modules.users.models import User

_AD_LIBRARY_HOSTS = frozenset({"facebook.com", "www.facebook.com", "ads.tiktok.com"})
_REVIEW_HOSTS = frozenset(
    {"trustpilot.com", "www.trustpilot.com", "reddit.com", "www.reddit.com"}
)
_PLATFORM_POLICY_HOSTS = frozenset(
    {
        "help.instagram.com",
        "transparency.meta.com",
        "www.facebook.com",
        "ads.tiktok.com",
        "support.tiktok.com",
    }
)


class CampaignEvidenceServiceAdapter:
    """Adapts organization RAG, the configured LLM, and permitted Wikipedia research."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.knowledge = OrganizationKnowledgeService(session)
        self.research = ResearchService(session)
        self.public_web = PublicWebResearchClient()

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
                        if not request.selected_product_ids
                        or citation.source_kind != "product"
                        or citation.source_id
                        in {str(value) for value in request.selected_product_ids}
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
        _organization, _owner = self._active_owner(request.organization_id)
        warnings: list[str] = []
        evidence_gaps: list[str] = []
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
                warnings=[
                    "Target language is unset; target-language research was skipped."
                ],
                evidence_gaps=["language_selection_missing"],
                metadata=EvidenceExecutionMetadata(
                    service_version="commercial-research-v1", provider="public_web"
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
        plan_queries = [
            (item.area, item.query)
            for item in request.plan.required_areas
            if item.query is not None
        ] + [(item.area, item.query) for item in request.plan.gap_followups]
        if len(plan_queries) > request.remaining_queries:
            plan_queries = plan_queries[: request.remaining_queries]
            warnings.append("Research was truncated to the remaining query budget.")
        seen_urls: set[str] = set()
        seen_hashes: set[str] = set()
        for area, query in plan_queries:
            if fetch_count >= request.remaining_fetches:
                break
            query_count += 1
            try:
                candidate_urls = await self.public_web.discover(
                    query,
                    request.target_language_code,
                    limit=min(2, request.remaining_fetches - fetch_count),
                )
            except PublicWebError as exc:
                unavailable_areas.add(area)
                failures.append(
                    ResearchAccessFailure(
                        area=area,
                        query=query[:500],
                        code=str(exc)[:64],
                        message="Public source discovery was unavailable or blocked.",
                    )
                )
                evidence_gaps.append(f"{area}_research_unavailable:{str(exc)[:48]}")
                continue
            for candidate_url in candidate_urls:
                if fetch_count >= request.remaining_fetches:
                    break
                if candidate_url in seen_urls:
                    continue
                seen_urls.add(candidate_url)
                try:
                    page = self.research.get_fresh_public_page(
                        organization=_organization,
                        url=candidate_url,
                        country_code=request.target_country_code,
                        ttl_hours=settings.CAMPAIGN_RESEARCH_SOURCE_TTL_HOURS,
                    )
                    if page is None:
                        page = await self.public_web.fetch(candidate_url)
                except PublicWebError as exc:
                    unavailable_areas.add(area)
                    failures.append(
                        ResearchAccessFailure(
                            area=area,
                            query=query[:500],
                            code=str(exc)[:64],
                            message="The public source could not be fetched or extracted.",
                        )
                    )
                    evidence_gaps.append(f"{area}_source_unavailable:{str(exc)[:48]}")
                    continue
                host = (urlsplit(page.url).hostname or "").lower()
                path = urlsplit(page.url).path.lower()
                if area == "platform_policy" and host not in _PLATFORM_POLICY_HOSTS:
                    evidence_gaps.append("platform_policy_source_not_official")
                    continue
                query_values = dict(
                    item.split("=", 1)
                    for item in urlsplit(page.url).query.split("&")
                    if "=" in item
                )
                is_ad_library = (
                    host in _AD_LIBRARY_HOSTS
                    and "/ads/library" in path
                    and bool(query_values.get("id"))
                )
                is_review_source = host in _REVIEW_HOSTS or "review" in path
                role: Literal[
                    "general",
                    "competitor_creative",
                    "customer_review",
                    "product_documentation",
                    "audience_research",
                ] = (
                    "competitor_creative"
                    if area in {"competitors", "creative_conventions"} and is_ad_library
                    else "customer_review"
                    if area == "consumer_psychology" and is_review_source
                    else "audience_research"
                    if area in {"audience", "interests", "consumer_psychology"}
                    else "general"
                )
                verified = is_ad_library
                paid_organic: Literal["paid", "organic", "unknown"] = (
                    "paid" if is_ad_library else "unknown"
                )
                try:
                    source_record = self.research.persist_public_page(
                        organization=_organization,
                        page=page,
                        category=area,
                        country_code=request.target_country_code,
                        source_role=role,
                        paid_organic=paid_organic,
                        publisher_verified=verified,
                        request_metadata={
                            "query_sha256": hashlib.sha256(query.encode()).hexdigest()
                        },
                        ttl_hours=settings.CAMPAIGN_RESEARCH_SOURCE_TTL_HOURS,
                    )
                except Exception:
                    self.session.rollback()
                    raise
                digest = source_record.content_hash or ""
                if not digest or digest in seen_hashes:
                    continue
                seen_hashes.add(digest)
                source = RetrievedSource(
                    source_record_id=source_record.id,
                    evidence_role=role,
                    paid_organic=paid_organic,
                    publisher_verified=verified,
                    source_type="public_web",
                    area=area,
                    url=source_record.url,
                    title=source_record.title,
                    publisher=source_record.publisher,
                    language_tag=source_record.language_tag,
                    country_code=None,
                    research_target_country_code=request.target_country_code,
                    published_at=(
                        source_record.published_at.isoformat()
                        if source_record.published_at
                        else None
                    ),
                    retrieved_at=source_record.retrieved_at.isoformat()
                    if source_record.retrieved_at
                    else None,
                    content_hash=digest,
                    status="fetched",
                    excerpt=page.excerpt[:4000],
                    dedupe_key=digest,
                )
                sources_by_id[source_record.id] = source
                area_ids[area].append(source_record.id)
                fetch_count += 1
                if role == "competitor_creative":
                    evidence_gaps = [
                        gap
                        for gap in evidence_gaps
                        if gap != "competitor_creative_examples_fewer_than_two_verified"
                    ]

        area_results: list[MarketResearchAreaResult] = []
        for area in REQUIRED_RESEARCH_AREAS:
            ids = list(dict.fromkeys(area_ids[area]))
            fetched_ids = [
                source_id
                for source_id in ids
                if sources_by_id[source_id].status == "fetched"
            ]
            if fetched_ids:
                status: Literal["available", "unknown", "unavailable"] = "available"
                reason = "Public sources were retrieved for this area; source and target-country applicability must be checked against the cited record."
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
        if (
            len(
                [
                    src
                    for src in sources_by_id.values()
                    if src.evidence_role == "competitor_creative"
                    and src.publisher_verified
                ]
            )
            < 2
        ):
            evidence_gaps.append("competitor_creative_examples_fewer_than_two_verified")
        if fetch_count >= request.remaining_fetches:
            warnings.append("Research stopped at the remaining fetch budget.")
        return MarketEvidenceResult(
            areas=area_results,
            sources=list(sources_by_id.values()),
            evidence_gaps=evidence_gaps,
            access_failures=failures,
            warnings=warnings,
            metadata=EvidenceExecutionMetadata(
                service_version="commercial-research-v2",
                provider="public_web",
                model_version="duckduckgo-html+public-web-v1",
                queries=query_count,
                fetches=fetch_count,
            ),
        )
