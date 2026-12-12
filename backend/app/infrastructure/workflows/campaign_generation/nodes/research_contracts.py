"""Typed contracts for the evidence and strategy campaign nodes.

Provider and domain behavior stays behind CampaignResearchServices; node
factories only validate inputs, invoke a capability and persist its result.
"""

from __future__ import annotations

from typing import Any, Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)


class PromptDocument(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    prompt_id: str = Field(min_length=1, max_length=128)
    version: str = Field(min_length=1, max_length=16)
    content: str = Field(min_length=1)
    content_hash: str = Field(min_length=64, max_length=64)


class CampaignGenerationPromptService(Protocol):
    def load(self, prompt_id: str, version: str) -> PromptDocument: ...


class EvidenceItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str = Field(min_length=1, max_length=128)
    kind: Literal["source", "knowledge_passage", "interest_role", "placement_rule"]
    title: str = Field(min_length=1, max_length=512)
    summary: str = Field(default="", max_length=4000)
    content_hash: str | None = Field(default=None, max_length=128)
    url: str | None = Field(default=None, max_length=2048)
    retrieved_at: str | None = Field(default=None, max_length=64)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    paid_organic: Literal["paid", "organic", "unknown"] | None = None


class ResearchNodeInput(BaseModel):
    """Bounded, typed view of upstream artifacts needed by one research node."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: UUID
    campaign_id: UUID
    generation_id: UUID
    source_country_code: str = Field(min_length=2, max_length=2)
    target_country_code: str = Field(min_length=2, max_length=2)
    target_language_code: str | None = Field(default=None, min_length=2, max_length=8)
    objective: str = Field(min_length=1, max_length=64)
    product_facts: dict[str, Any] = Field(default_factory=dict)
    approved_claims: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    organization_context: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    research_questions: list[str] = Field(default_factory=list, max_length=32)
    evidence: list[EvidenceItem] = Field(default_factory=list, max_length=100)
    upstream: dict[str, Any] = Field(default_factory=dict)


class MotivationAnalogue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    audience: str = Field(min_length=1, max_length=500)
    motivation: str = Field(min_length=1, max_length=1000)
    source_audience: str | None = Field(default=None, max_length=500)
    difference: str = Field(min_length=1, max_length=1000)
    confidence: Literal["high", "medium", "low", "unknown"] = "unknown"
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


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
    motivation_analogues: list[MotivationAnalogue] = Field(default_factory=list, max_length=3)
    interest_mappings: list[InterestMapping] = Field(default_factory=list, max_length=50)
    unknowns: list[str] = Field(default_factory=list, max_length=50)
    warnings: list[str] = Field(default_factory=list, max_length=50)


class CreativeExampleAssessment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str = Field(min_length=1, max_length=128)
    paid_organic: Literal["paid", "organic", "unknown"]
    hook: str = Field(default="", max_length=1000)
    format: str = Field(default="", max_length=255)
    register: str = Field(default="", max_length=255)
    humor: str = Field(default="", max_length=500)
    pacing: str = Field(default="", max_length=500)
    visual_convention: str = Field(default="", max_length=1000)


class CompetitorConventionResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["available", "insufficient_evidence", "unavailable"]
    examples: list[CreativeExampleAssessment] = Field(default_factory=list, max_length=20)
    observed_conventions: list[str] = Field(default_factory=list, max_length=20)
    limitations: list[str] = Field(default_factory=list, max_length=30)
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)


class OfferDecision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    field: Literal[
        "currency", "units", "price", "shipping", "guarantee", "availability", "cta", "claim"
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


class PlacementRulesResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["verified", "unverified", "unavailable"]
    platform: Literal["instagram", "tiktok"]
    placement: str = Field(min_length=1, max_length=64)
    constraints: list[PlacementConstraint] = Field(default_factory=list, max_length=50)
    checked_at: str | None = Field(default=None, max_length=64)
    warnings: list[str] = Field(default_factory=list, max_length=30)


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


class CampaignResearchServices(Protocol):
    """Bounded domain/provider capability adapter; no SDKs are used by nodes."""

    async def prepare_n08_input(self, state: CampaignGenerationState) -> ResearchNodeInput: ...

    async def map_audience_and_interests(
        self, node_input: ResearchNodeInput, prompt: PromptDocument
    ) -> AudienceInterestResult: ...

    async def prepare_n09_input(self, state: CampaignGenerationState) -> ResearchNodeInput: ...

    async def assess_competitors_and_conventions(
        self, node_input: ResearchNodeInput, prompt: PromptDocument
    ) -> CompetitorConventionResult: ...

    async def prepare_n10_input(self, state: CampaignGenerationState) -> ResearchNodeInput: ...

    async def assess_consumer_and_offer_fit(
        self, node_input: ResearchNodeInput, prompt: PromptDocument
    ) -> ConsumerOfferResult: ...

    async def prepare_n11_input(self, state: CampaignGenerationState) -> ResearchNodeInput: ...

    async def verify_placement_constraints(
        self, node_input: ResearchNodeInput
    ) -> PlacementRulesResult: ...

    async def prepare_n12_input(self, state: CampaignGenerationState) -> ResearchNodeInput: ...

    async def synthesize_strategy(
        self, node_input: ResearchNodeInput, prompt: PromptDocument
    ) -> StrategyResult: ...

