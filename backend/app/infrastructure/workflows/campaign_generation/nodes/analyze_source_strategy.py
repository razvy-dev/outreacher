"""N04: infer source persuasion strategy with traceable input references."""

from __future__ import annotations

from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

Provenance = Literal["supplied", "inferred", "verified"]
StrategyFieldName = Literal[
    "hook",
    "audience",
    "pain_point",
    "desire",
    "emotional_appeal",
    "positioning",
    "trust_signal",
    "conversion_mechanism",
    "brand_invariant",
]


class SourceEvidenceSpan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str = Field(min_length=1, max_length=128)
    source: Literal["copy", "transcript", "on_screen_text", "scene", "visual_scene"]
    quote: str | None = Field(default=None, max_length=2000)
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def require_location(self) -> SourceEvidenceSpan:
        if self.source == "copy" and not self.quote:
            raise ValueError("Copy evidence must include the supporting quote.")
        if self.source != "copy" and (
            self.start_ms is None or self.end_ms is None or self.end_ms <= self.start_ms
        ):
            raise ValueError("Media evidence must include a valid time range.")
        return self


class SourceStrategyInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    original_copy: str = Field(default="", max_length=20000)
    supplied_audience: str | None = Field(default=None, max_length=2000)
    supplied_objective: str = Field(min_length=1, max_length=128)
    supplied_offer: str | None = Field(default=None, max_length=4000)
    transcript: list[dict[str, object]] = Field(default_factory=list, max_length=10000)
    on_screen_text: list[dict[str, object]] = Field(
        default_factory=list, max_length=10000
    )
    scene_candidates: list[dict[str, object]] = Field(
        default_factory=list, max_length=120
    )
    strategy_inferences_are_measured_performance: bool = False


class StrategyObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    field: StrategyFieldName
    value: str = Field(min_length=1, max_length=2000)
    provenance: Provenance
    evidence: list[SourceEvidenceSpan] = Field(min_length=1, max_length=30)
    confidence: Literal["high", "medium", "low", "unknown"] = "unknown"


class SourceStrategyAnalysis(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1"] = "1"
    objective: str = Field(min_length=1, max_length=128)
    objective_provenance: Literal["supplied", "inferred", "verified"]
    objective_evidence: list[SourceEvidenceSpan] = Field(min_length=1, max_length=30)
    observations: list[StrategyObservation] = Field(min_length=1, max_length=9)
    performance_note: str = "This is an interpretation of the supplied creative, not measured campaign performance."
    warnings: list[str] = Field(default_factory=list, max_length=50)


class SourceStrategyService(Protocol):
    async def analyze_source_strategy(
        self, source: SourceStrategyInput
    ) -> SourceStrategyAnalysis: ...


async def analyze_source_strategy(
    source: SourceStrategyInput,
    *,
    analyzer: SourceStrategyService,
) -> SourceStrategyAnalysis:
    """Produce evidence-linked source-strategy observations.

    Provider output is validated before return. Supplied facts must be labeled
    supplied; interpretations stay inferred unless an external evidence service
    has verified them. This function does not infer or claim campaign results.
    """
    result = await analyzer.analyze_source_strategy(source)
    warnings = list(result.warnings)
    if source.strategy_inferences_are_measured_performance:
        warnings.append(
            "Source strategy interpretations cannot be treated as measured performance."
        )
    observations = result.observations
    if (
        result.objective_provenance == "supplied"
        and result.objective != source.supplied_objective
    ):
        warnings.append("Returned supplied objective differs from the campaign input.")
    if source.supplied_audience and not any(
        item.field == "audience" and item.provenance == "supplied"
        for item in observations
    ):
        warnings.append("Supplied audience was not explicitly represented as supplied.")
    if source.supplied_offer and not any(
        item.provenance == "supplied"
        and any(
            "offer" in span.quote.casefold() for span in item.evidence if span.quote
        )
        for item in observations
    ):
        warnings.append(
            "The supplied offer could not be located in the analysis evidence."
        )
    return result.model_copy(update={"warnings": warnings})
