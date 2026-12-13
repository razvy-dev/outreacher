"""Typed contracts for the evidence and strategy campaign nodes.

Provider and domain behavior stays behind CampaignResearchServices; node
factories only validate inputs, invoke a capability and persist its result.
"""

from __future__ import annotations

from typing import Any, Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.infrastructure.ai.prompts.document import (
    CampaignGenerationPromptService,
    PromptDocument,
)
from app.infrastructure.workflows.campaign_generation.artifacts import (
    ClaimReference,
    EvidenceReference,
    NormalizedBox,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

__all__ = [
    "CampaignGenerationPromptService",
    "PromptDocument",
    "EvidenceItem",
    "ResearchNodeInput",
    "CampaignNodeUsage",
    "CampaignNodeExecution",
    "AudienceInterpretation",
    "MotivationAnalogue",
    "InterestMapping",
    "AudienceInterestResult",
    "CreativeExampleAssessment",
    "CompetitorConventionResult",
    "OfferDecision",
    "ConsumerOfferResult",
    "PlacementConstraint",
    "NormalizedBox",
    "PlacementRulesResult",
    "StrategyResult",
    "CampaignResearchServices",
]


class EvidenceItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str = Field(min_length=1, max_length=128)
    kind: Literal[
        "source",
        "knowledge_passage",
        "interest_role",
        "placement_rule",
        "product_record",
    ]
    title: str = Field(min_length=1, max_length=512)
    publisher: str | None = Field(default=None, max_length=255)
    advertiser: str | None = Field(default=None, max_length=255)
    summary: str = Field(default="", max_length=4000)
    content_hash: str | None = Field(default=None, max_length=128)
    url: str | None = Field(default=None, max_length=2048)
    retrieved_at: str | None = Field(default=None, max_length=64)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    research_target_country_code: str | None = Field(
        default=None, min_length=2, max_length=2
    )
    language_tag: str | None = Field(default=None, min_length=2, max_length=8)
    applicability: Literal["verified", "unverified", "unknown"] = "unknown"
    evidence_role: Literal[
        "general",
        "competitor_creative",
        "customer_review",
        "product_documentation",
        "audience_research",
    ] = "general"
    source_type: Literal["wikipedia", "public_web", "user_supplied"] = "public_web"
    access_status: Literal["fetched", "supplied_unverified", "inaccessible"] = "fetched"
    publisher_verified: bool = False
    paid_organic: Literal["paid", "organic", "unknown"] | None = None


class ResearchNodeInput(BaseModel):
    """Bounded, typed view of upstream artifacts needed by one research node."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: UUID
    campaign_id: UUID
    generation_id: UUID
    workflow_run_id: UUID
    source_country_code: str = Field(min_length=2, max_length=2)
    target_country_code: str = Field(min_length=2, max_length=2)
    target_language_code: str | None = Field(default=None, min_length=2, max_length=8)
    platform: Literal["instagram", "tiktok"] | None = None
    placement: str | None = Field(default=None, max_length=64)
    objective: str = Field(min_length=1, max_length=64)
    source_copy: str = Field(min_length=1, max_length=12000)
    product_facts: dict[str, Any] = Field(default_factory=dict)
    approved_claims: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    organization_context: list[dict[str, Any]] = Field(
        default_factory=list, max_length=100
    )
    research_questions: list[str] = Field(default_factory=list, max_length=32)
    evidence: list[EvidenceItem] = Field(default_factory=list, max_length=100)
    upstream: dict[str, Any] = Field(default_factory=dict)


class CampaignNodeUsage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_usd: float | None = Field(default=None, ge=0)


class CampaignNodeExecution(BaseModel):
    """Validated service output plus provider and usage metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    output: dict[str, Any]
    service_version: str = Field(min_length=1, max_length=64)
    provider: str | None = Field(default=None, max_length=64)
    model_version: str | None = Field(default=None, max_length=128)
    usage: CampaignNodeUsage = Field(default_factory=CampaignNodeUsage)
    evidence_refs: list[EvidenceReference] = Field(default_factory=list, max_length=100)
    claims: list[ClaimReference] = Field(default_factory=list, max_length=100)


class MotivationAnalogue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    audience: str = Field(min_length=1, max_length=500)
    motivation: str = Field(min_length=1, max_length=1000)
    source_audience: str | None = Field(default=None, max_length=500)
    difference: str = Field(min_length=1, max_length=1000)
    confidence: Literal["high", "medium", "low", "unknown"] = "unknown"
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


class AudienceInterpretation(BaseModel):
    """LLM result before deterministic interest taxonomy matching."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    motivation_analogues: list[MotivationAnalogue] = Field(
        default_factory=list, max_length=3
    )
    source_interest_ids: list[UUID] = Field(default_factory=list, max_length=20)
    unknowns: list[str] = Field(default_factory=list, max_length=50)
    warnings: list[str] = Field(default_factory=list, max_length=50)


class InterestMapping(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_interest_id: str = Field(min_length=1, max_length=128)
    source_label: str = Field(min_length=1, max_length=255)
    target_interest_id: str | None = Field(default=None, max_length=128)
    target_label: str | None = Field(default=None, max_length=255)
    match_kind: Literal["same_entity", "analog", "unresolved"]
    score_mode: Literal["quantitative", "qualitative", "unknown"]
    reason: str = Field(min_length=1, max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


class AudienceInterestResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["available", "unavailable"]
    motivation_analogues: list[MotivationAnalogue] = Field(
        default_factory=list, max_length=3
    )
    interest_mappings: list[InterestMapping] = Field(
        default_factory=list, max_length=50
    )
    unknowns: list[str] = Field(default_factory=list, max_length=50)
    warnings: list[str] = Field(default_factory=list, max_length=50)


class CreativeExampleAssessment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str = Field(min_length=1, max_length=128)
    paid_organic: Literal["paid", "organic", "unknown"]
    hook: str = Field(default="", max_length=1000)
    format: str = Field(default="", max_length=255)
    linguistic_register: str = Field(default="", max_length=255)
    humor: str = Field(default="", max_length=500)
    pacing: str = Field(default="", max_length=500)
    visual_convention: str = Field(default="", max_length=1000)


class CompetitorConventionResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["available", "insufficient_evidence", "unavailable"]
    examples: list[CreativeExampleAssessment] = Field(
        default_factory=list, max_length=20
    )
    observed_conventions: list[str] = Field(default_factory=list, max_length=20)
    limitations: list[str] = Field(default_factory=list, max_length=30)
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)


class OfferDecision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    field: Literal[
        "currency",
        "units",
        "price",
        "shipping",
        "guarantee",
        "availability",
        "cta",
        "claim",
    ]
    source_value: str | None = Field(default=None, max_length=1000)
    recommendation: Literal["keep", "adapt", "needs_approval", "unknown"]
    proposed_value: str | None = Field(default=None, max_length=1000)
    rationale: str = Field(min_length=1, max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


class ConsumerOfferResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["available", "unavailable"]
    motivations: list[str] = Field(default_factory=list, max_length=30)
    objections: list[str] = Field(default_factory=list, max_length=30)
    trust_signals: list[str] = Field(default_factory=list, max_length=30)
    purchasing_context: list[str] = Field(default_factory=list, max_length=30)
    offer_decisions: list[OfferDecision] = Field(default_factory=list, max_length=40)
    unknowns: list[str] = Field(default_factory=list, max_length=50)
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)


class PlacementConstraint(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str = Field(min_length=1, max_length=64)
    value: str = Field(min_length=1, max_length=500)
    source_url: str = Field(min_length=1, max_length=2048)
    source_version: str = Field(min_length=1, max_length=128)
    checked_at: str = Field(min_length=1, max_length=64)
    evidence_id: str = Field(min_length=1, max_length=128)
    safe_zone: NormalizedBox | None = None


class PlacementRulesResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["verified", "unverified", "unavailable"]
    platform: Literal["instagram", "tiktok"] | None = None
    placement: str | None = Field(default=None, max_length=64)
    constraints: list[PlacementConstraint] = Field(default_factory=list, max_length=50)
    checked_at: str | None = Field(default=None, max_length=64)
    rule_set_version: str | None = Field(default=None, max_length=128)
    aspect_ratio: float | None = Field(default=None, gt=0, le=10)
    min_duration_ms: int | None = Field(default=None, ge=0)
    max_duration_ms: int | None = Field(default=None, ge=1)
    warnings: list[str] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def validate_duration_range(self) -> PlacementRulesResult:
        if (
            self.min_duration_ms is not None
            and self.max_duration_ms is not None
            and self.min_duration_ms > self.max_duration_ms
        ):
            raise ValueError("placement duration range is invalid")
        return self


class StrategyResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["ready", "blocked", "insufficient_evidence"]
    audience: str = Field(min_length=1, max_length=1000)
    positioning: str = Field(min_length=1, max_length=1000)
    hook: str = Field(min_length=1, max_length=1000)
    problem: str = Field(min_length=1, max_length=1000)
    benefit: str = Field(min_length=1, max_length=1000)
    proof: list[str] = Field(default_factory=list, max_length=30)
    objections: list[str] = Field(default_factory=list, max_length=30)
    approved_offer_cta: str = Field(min_length=1, max_length=1000)
    brand_constraints: list[str] = Field(default_factory=list, max_length=50)
    scene_instructions: list[str] = Field(default_factory=list, max_length=50)
    material_change_rationale: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=100)
    contradictions: list[str] = Field(default_factory=list, max_length=50)
    unresolved_claims: list[str] = Field(default_factory=list, max_length=50)
    warnings: list[str] = Field(default_factory=list, max_length=50)

    @field_validator(
        "proof",
        "objections",
        "brand_constraints",
        "scene_instructions",
        "evidence_ids",
        "contradictions",
        "unresolved_claims",
        "warnings",
        mode="before",
    )
    @classmethod
    def coerce_text_list(cls, value: object) -> object:
        """Models sometimes return one string or a keyed object for a list."""
        return coerce_str_list(value)


def coerce_str_list(value: object) -> object:
    if value is None:
        return []
    if isinstance(value, str):
        lines = [line.strip(" -*\t") for line in value.splitlines()]
        return [line for line in lines if line] or []
    if isinstance(value, dict):
        return [
            f"{key}: {item}"
            if not isinstance(item, (list, dict))
            else f"{key}: {item!s}"
            for key, item in value.items()
        ]
    if isinstance(value, list):
        return [
            item
            if isinstance(item, str)
            else "; ".join(f"{k}: {v}" for k, v in item.items())
            if isinstance(item, dict)
            else str(item)
            for item in value
        ]
    return value


class CampaignResearchServices(Protocol):
    """Bounded domain/provider capability adapter; no SDKs are used by nodes."""

    def service_version(self, node_id: str) -> str: ...

    async def prepare_n08_input(
        self, state: CampaignGenerationState
    ) -> ResearchNodeInput: ...

    async def map_audience_and_interests(
        self, node_input: ResearchNodeInput, prompt: PromptDocument
    ) -> CampaignNodeExecution: ...

    async def prepare_n09_input(
        self, state: CampaignGenerationState
    ) -> ResearchNodeInput: ...

    async def assess_competitors_and_conventions(
        self, node_input: ResearchNodeInput, prompt: PromptDocument
    ) -> CampaignNodeExecution: ...

    async def prepare_n10_input(
        self, state: CampaignGenerationState
    ) -> ResearchNodeInput: ...

    async def assess_consumer_and_offer_fit(
        self, node_input: ResearchNodeInput, prompt: PromptDocument
    ) -> CampaignNodeExecution: ...

    async def prepare_n11_input(
        self, state: CampaignGenerationState
    ) -> ResearchNodeInput: ...

    async def verify_placement_constraints(
        self, node_input: ResearchNodeInput
    ) -> CampaignNodeExecution: ...

    async def prepare_n12_input(
        self, state: CampaignGenerationState
    ) -> ResearchNodeInput: ...

    async def synthesize_strategy(
        self, node_input: ResearchNodeInput, prompt: PromptDocument
    ) -> CampaignNodeExecution: ...
