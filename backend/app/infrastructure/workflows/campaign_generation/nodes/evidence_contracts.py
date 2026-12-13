"""Typed inputs, outputs, and injected service boundary for N05–N07."""

from __future__ import annotations

from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.infrastructure.ai.prompts.document import (
    PromptDocument,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

ResearchArea = Literal[
    "audience",
    "interests",
    "competitors",
    "consumer_psychology",
    "offer_fit",
    "creative_conventions",
    "platform_policy",
]

REQUIRED_RESEARCH_AREAS: tuple[ResearchArea, ...] = (
    "audience",
    "interests",
    "competitors",
    "consumer_psychology",
    "offer_fit",
    "creative_conventions",
    "platform_policy",
)
N06_PROMPT_ID = "campaign_generation.plan_research"
N06_PROMPT_VERSION = "1.1"
MAX_RESEARCH_QUERIES = 20
MAX_RESEARCH_FETCHES = 40


class EvidenceExecutionMetadata(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    service_version: str = Field(default="1", min_length=1, max_length=64)
    provider: str | None = Field(default=None, max_length=64)
    model_version: str | None = Field(default=None, max_length=128)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    queries: int = Field(default=0, ge=0)
    fetches: int = Field(default=0, ge=0)
    model_calls: int = Field(default=0, ge=0)


class KnowledgeQuestion(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str = Field(min_length=1, max_length=48)
    question: str = Field(min_length=3, max_length=500)
    top_k: int = Field(default=3, ge=1, le=5)


class KnowledgeRetrievalInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: UUID
    target_country_code: str = Field(pattern=r"^[A-Z]{2}$")
    questions: list[KnowledgeQuestion] = Field(min_length=1, max_length=5)
    remaining_model_calls: int = Field(default=0, ge=0)
    selected_product_ids: list[UUID] = Field(default_factory=list, max_length=20)


class KnowledgeCitation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    passage_id: UUID
    source_kind: str = Field(min_length=1, max_length=32)
    source_id: str = Field(min_length=1, max_length=128)
    source_title: str = Field(min_length=1, max_length=512)
    locator: str | None = Field(default=None, max_length=128)
    excerpt: str = Field(max_length=1200)
    score: float = Field(ge=0, le=1)


class KnowledgeAreaResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str = Field(min_length=1, max_length=48)
    citations: list[KnowledgeCitation] = Field(default_factory=list, max_length=5)


class KnowledgeRetrievalResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: UUID
    index_revision: int = Field(ge=0)
    index_stale: bool
    stale_sources_excluded: int = Field(ge=0)
    areas: list[KnowledgeAreaResult] = Field(min_length=1, max_length=5)
    warnings: list[str] = Field(default_factory=list, max_length=30)
    metadata: EvidenceExecutionMetadata = Field(
        default_factory=EvidenceExecutionMetadata
    )


class DocumentedGap(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    gap_id: str = Field(min_length=1, max_length=64)
    area: ResearchArea
    reason: str = Field(min_length=1, max_length=500)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


class ResearchPlanInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: UUID
    campaign_id: UUID
    generation_id: UUID
    source_country_code: str = Field(pattern=r"^[A-Z]{2}$")
    target_country_code: str = Field(pattern=r"^[A-Z]{2}$")
    target_country_name: str = Field(min_length=1, max_length=128)
    target_language_code: str | None = Field(default=None, pattern=r"^[a-z]{2,3}$")
    objective: str = Field(min_length=1, max_length=64)
    source_copy: str = Field(min_length=1, max_length=12000)
    product_context: list[str] = Field(default_factory=list, max_length=100)
    organization_context: list[KnowledgeCitation] = Field(
        default_factory=list, max_length=25
    )
    index_stale: bool
    documented_gaps: list[DocumentedGap] = Field(default_factory=list, max_length=32)
    remaining_queries: int = Field(ge=0, le=MAX_RESEARCH_QUERIES)
    remaining_model_calls: int = Field(ge=0)


class ResearchAreaPlan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    area: ResearchArea
    rationale: str = Field(min_length=1, max_length=500)
    query: str | None = Field(default=None, min_length=4, max_length=500)

    @field_validator("query")
    @classmethod
    def reject_urls(cls, value: str | None) -> str | None:
        if value is None:
            return None
        lowered = value.lower()
        if "http://" in lowered or "https://" in lowered or "www." in lowered:
            raise ValueError("research queries must not contain URLs")
        return value.strip()


class GapFollowupQuery(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    gap_id: str = Field(min_length=1, max_length=64)
    area: ResearchArea
    query: str = Field(min_length=4, max_length=500)
    rationale: str = Field(min_length=1, max_length=500)

    @field_validator("query")
    @classmethod
    def reject_urls(cls, value: str) -> str:
        lowered = value.lower()
        if "http://" in lowered or "https://" in lowered or "www." in lowered:
            raise ValueError("research queries must not contain URLs")
        return value.strip()


class ResearchPlanResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["planned", "budget_exhausted", "unavailable"]
    required_areas: list[ResearchAreaPlan] = Field(min_length=7, max_length=7)
    gap_followups: list[GapFollowupQuery] = Field(default_factory=list, max_length=13)
    warnings: list[str] = Field(default_factory=list, max_length=30)
    metadata: EvidenceExecutionMetadata = Field(
        default_factory=EvidenceExecutionMetadata
    )

    @model_validator(mode="after")
    def validate_coverage_and_followups(self) -> ResearchPlanResult:
        areas = [item.area for item in self.required_areas]
        if set(areas) != set(REQUIRED_RESEARCH_AREAS) or len(set(areas)) != 7:
            raise ValueError("the research plan must cover all seven required areas")
        if self.status in {"budget_exhausted", "unavailable"} and self.gap_followups:
            raise ValueError("an unavailable plan cannot contain follow-up queries")
        if self.status in {"budget_exhausted", "unavailable"} and any(
            item.query is not None for item in self.required_areas
        ):
            raise ValueError("a budget-exhausted plan cannot contain market queries")
        if self.status == "planned" and any(
            item.query is None for item in self.required_areas
        ):
            raise ValueError("a planned result must include a query for every area")
        return self

    def query_count(self) -> int:
        return sum(item.query is not None for item in self.required_areas) + len(
            self.gap_followups
        )


class MarketResearchInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: UUID
    campaign_id: UUID
    generation_id: UUID
    source_country_code: str = Field(pattern=r"^[A-Z]{2}$")
    target_country_code: str = Field(pattern=r"^[A-Z]{2}$")
    target_language_code: str | None = Field(default=None, pattern=r"^[a-z]{2,3}$")
    plan: ResearchPlanResult
    remaining_queries: int = Field(ge=0, le=MAX_RESEARCH_QUERIES)
    remaining_fetches: int = Field(ge=0, le=MAX_RESEARCH_FETCHES)


class RetrievedSource(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_record_id: UUID
    evidence_role: Literal[
        "general",
        "competitor_creative",
        "customer_review",
        "product_documentation",
        "audience_research",
    ] = "general"
    paid_organic: Literal["paid", "organic", "unknown"] = "unknown"
    publisher_verified: bool = False
    source_type: Literal["wikipedia", "public_web", "user_supplied"] = "public_web"
    area: ResearchArea
    url: str = Field(min_length=1, max_length=2048)
    title: str = Field(min_length=1, max_length=512)
    publisher: str = Field(min_length=1, max_length=255)
    language_tag: str = Field(min_length=2, max_length=8)
    country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    research_target_country_code: str | None = Field(
        default=None, pattern=r"^[A-Z]{2}$"
    )
    published_at: str | None = Field(default=None, max_length=64)
    retrieved_at: str | None = Field(default=None, max_length=64)
    content_hash: str | None = Field(default=None, min_length=64, max_length=128)
    status: Literal["fetched", "unavailable"]
    excerpt: str | None = Field(default=None, max_length=4000)
    dedupe_key: str = Field(min_length=1, max_length=128)

    @field_validator("url")
    @classmethod
    def require_https(cls, value: str) -> str:
        from urllib.parse import urlsplit

        parsed = urlsplit(value)
        if (
            parsed.scheme.lower() != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or any(ord(char) < 32 for char in value)
        ):
            raise ValueError("retrieved sources must use HTTPS")
        return value

    @model_validator(mode="after")
    def fetched_source_has_payload_metadata(self) -> RetrievedSource:
        if self.status == "fetched" and (
            not self.content_hash or not self.retrieved_at
        ):
            raise ValueError("fetched sources require retrieval time and content hash")
        return self


class ResearchAccessFailure(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    area: ResearchArea
    query: str = Field(min_length=1, max_length=500)
    source_record_id: UUID | None = None
    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=500)


class MarketResearchAreaResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    area: ResearchArea
    status: Literal["available", "unknown", "unavailable"]
    source_record_ids: list[UUID] = Field(default_factory=list, max_length=40)
    reason: str | None = Field(default=None, max_length=500)


class MarketEvidenceResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_gaps: list[str] = Field(default_factory=list, max_length=40)
    areas: list[MarketResearchAreaResult] = Field(min_length=7, max_length=7)
    sources: list[RetrievedSource] = Field(default_factory=list, max_length=40)
    access_failures: list[ResearchAccessFailure] = Field(
        default_factory=list, max_length=40
    )
    warnings: list[str] = Field(default_factory=list, max_length=40)
    metadata: EvidenceExecutionMetadata = Field(
        default_factory=EvidenceExecutionMetadata
    )

    @model_validator(mode="after")
    def validate_references(self) -> MarketEvidenceResult:
        areas = [item.area for item in self.areas]
        if set(areas) != set(REQUIRED_RESEARCH_AREAS) or len(set(areas)) != 7:
            raise ValueError("market evidence must return every required area")
        known_ids = {source.source_record_id for source in self.sources}
        if any(
            source_id not in known_ids
            for area in self.areas
            for source_id in area.source_record_ids
        ):
            raise ValueError("area references must point to returned source records")
        return self


class CampaignEvidenceServices(Protocol):
    """Domain/provider operations called by the N05–N07 orchestration nodes."""

    async def retrieve_org_knowledge(
        self, request: KnowledgeRetrievalInput
    ) -> KnowledgeRetrievalResult: ...

    async def plan_research(
        self, request: ResearchPlanInput, prompt: PromptDocument
    ) -> ResearchPlanResult: ...

    async def research_market_evidence(
        self, request: MarketResearchInput
    ) -> MarketEvidenceResult: ...


class EvidenceNodeState(CampaignGenerationState, total=False):
    pass
