"""Typed schemas for country-level cultural risk and calendar fit guardrails."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ConfidenceLevel = Literal["high", "medium", "low", "unknown"]
SourceTier = Literal[
    "verified_org_rule", "verified_official", "secondary_reference", "model_hypothesis"
]


class AudienceSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    icp_name: str | None = Field(default=None, max_length=120)
    age_min: int | None = Field(default=None, ge=0, le=120)
    age_max: int | None = Field(default=None, ge=0, le=120)
    minors_share: float | None = Field(default=None, ge=0, le=100)
    group_types: list[str] = Field(default_factory=list, max_length=20)
    payer: str = Field(default="unknown", max_length=32)

    @property
    def includes_families_or_minors(self) -> bool | None:
        if "family" in self.group_types or self.payer == "parents":
            return True
        if self.minors_share is not None and self.minors_share > 0:
            return True
        if self.age_min is not None and self.age_min < 18:
            return True
        if not self.group_types and self.minors_share is None and self.age_min is None:
            return None
        return False


class CulturalRiskFinding(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    finding_id: str = Field(min_length=1, max_length=128)
    scope: Literal[
        "campaign_copy", "short_transcript", "short_voiceover", "visual_frame_ocr"
    ]
    short_id: UUID | None = None
    category: Literal[
        "language_idiom",
        "gesture_symbol",
        "behavior_norm",
        "visual_reference",
        "religious_historical",
        "translation_ambiguity",
    ]
    severity: Literal["critical", "high", "medium", "low"]
    status: Literal["confirmed_risk", "needs_review", "cleared", "overridden"]
    target_excerpt: str = Field(min_length=1, max_length=1000)
    timestamp_ms: int | None = Field(default=None, ge=0)
    context_classification: Literal[
        "literal_endorsement",
        "historical_quote",
        "negation",
        "critical_discussion",
        "educational",
        "unclear",
    ] = "unclear"
    country_code: str = Field(min_length=2, max_length=2)
    explanation: str = Field(min_length=1, max_length=2000)
    recommendation: Literal["avoid", "rephrase", "human_review", "no_known_risk"]
    suggested_alternative: str | None = Field(default=None, max_length=1000)
    confidence: ConfidenceLevel = "unknown"
    source_tier: SourceTier = "model_hypothesis"
    evidence_ids: list[str] = Field(default_factory=list, max_length=30)
    source_urls: list[str] = Field(default_factory=list, max_length=20)
    retrieved_at: datetime | None = None
    valid_until: datetime | None = None
    unknowns: list[str] = Field(default_factory=list, max_length=20)


class CulturalRiskAssessment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1"] = "1"
    country_code: str = Field(min_length=2, max_length=2)
    status: Literal["clear", "review_required", "blocked"]
    findings: list[CulturalRiskFinding] = Field(default_factory=list, max_length=100)
    confirmed_prohibitions: list[str] = Field(default_factory=list, max_length=100)
    unknowns: list[str] = Field(default_factory=list, max_length=50)
    warnings: list[str] = Field(default_factory=list, max_length=50)
    prompt_id: str | None = Field(default=None, max_length=128)
    prompt_hash: str | None = Field(default=None, max_length=64)


class CalendarSignal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    signal_id: str = Field(min_length=1, max_length=128)
    signal_type: Literal[
        "sensitive_conflict",
        "audience_likely_unavailable",
        "potentially_favorable",
        "unknown",
    ]
    category: Literal[
        "religious_cultural_holiday",
        "commemoration_mourning",
        "school_holiday",
        "public_vacation_period",
        "unknown",
    ]
    title: str = Field(min_length=1, max_length=500)
    start_date: date | None = None
    end_date: date | None = None
    country_code: str = Field(min_length=2, max_length=2)
    scope: Literal["national", "partial_country", "unknown"] = "unknown"
    relevant_audience: str = Field(default="unknown", max_length=255)
    explanation: str = Field(min_length=1, max_length=2000)
    recommendation: Literal[
        "reschedule",
        "adapt_tone",
        "human_review",
        "proceed_with_caution",
        "unknown",
    ]
    alternative_windows: list[str] = Field(default_factory=list, max_length=10)
    confidence: ConfidenceLevel = "unknown"
    source_tier: SourceTier = "verified_official"
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)
    source_urls: list[str] = Field(default_factory=list, max_length=20)
    retrieved_at: datetime | None = None
    unknowns: list[str] = Field(default_factory=list, max_length=20)


class CalendarFitAssessment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1"] = "1"
    country_code: str = Field(min_length=2, max_length=2)
    event_format: str = Field(default="paid_ad_campaign", max_length=64)
    campaign_start_date: date | None = None
    campaign_end_date: date | None = None
    status: Literal["clear", "review_required", "conflict_detected", "unknown"]
    signals: list[CalendarSignal] = Field(default_factory=list, max_length=100)
    alternative_windows: list[str] = Field(default_factory=list, max_length=10)
    unknowns: list[str] = Field(default_factory=list, max_length=50)
    warnings: list[str] = Field(default_factory=list, max_length=50)
    prompt_id: str | None = Field(default=None, max_length=128)
    prompt_hash: str | None = Field(default=None, max_length=64)


class GuardrailReviewDecision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    approval_id: UUID
    artifact_id: UUID
    artifact_hash: str = Field(min_length=64, max_length=64)
    gate: str = Field(min_length=1, max_length=32)
    decision: Literal["approved", "overridden", "rejected"]
    decided_by_user_id: UUID
    rationale: str | None = None
    created_at: datetime


class GuardrailBundle(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1"] = "1"
    country_code: str = Field(min_length=2, max_length=2)
    overall_status: Literal["clear", "review_required", "blocked"]
    cultural_risk: CulturalRiskAssessment
    calendar_fit: CalendarFitAssessment
    input_hash: str = Field(min_length=64, max_length=64)
    evaluated_at: datetime
