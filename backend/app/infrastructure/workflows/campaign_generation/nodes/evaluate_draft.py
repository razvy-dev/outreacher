"""N17: validate and score a campaign draft against the fixed quality rubric."""

from __future__ import annotations

from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

RubricDimension = Literal[
    "objective_alignment",
    "audience_relevance",
    "cultural_fit",
    "persuasive_clarity",
    "differentiation",
    "brand_fidelity",
    "evidence_support",
]
RUBRIC_DIMENSIONS = frozenset(
    {
        "objective_alignment",
        "audience_relevance",
        "cultural_fit",
        "persuasive_clarity",
        "differentiation",
        "brand_fidelity",
        "evidence_support",
    }
)


class EvaluationDraftInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    objective: str = Field(min_length=1, max_length=500)
    audience: str = Field(min_length=1, max_length=2000)
    culture_and_market_context: str = Field(min_length=1, max_length=4000)
    headline: str = Field(default="", max_length=1000)
    body: str = Field(default="", max_length=10000)
    call_to_action: str = Field(default="", max_length=1000)
    positioning: str = Field(default="", max_length=2000)
    offer: str = Field(default="", max_length=2000)
    proof: list[str] = Field(default_factory=list, max_length=30)
    brand_constraints: list[str] = Field(default_factory=list, max_length=50)
    mandatory_disclaimers: list[str] = Field(default_factory=list, max_length=30)
    prohibited_content: list[str] = Field(default_factory=list, max_length=100)
    approved_claim_ids: list[str] = Field(default_factory=list, max_length=100)
    referenced_claim_ids: list[str] = Field(default_factory=list, max_length=100)
    evidence_ids: list[str] = Field(default_factory=list, max_length=100)
    landing_page_url: str | None = Field(default=None, max_length=2048)
    landing_page_facts: list[str] = Field(default_factory=list, max_length=100)
    placement_status: Literal["verified", "unverified", "unavailable"] = "unverified"
    placement_checks: list[str] = Field(default_factory=list, max_length=50)
    critical_issues: list[str] = Field(default_factory=list, max_length=100)
    cultural_risk_status: Literal["clear", "review_required", "blocked"] = "clear"
    calendar_fit_status: Literal[
        "clear", "review_required", "conflict_detected", "unknown"
    ] = "clear"
    cultural_prohibitions: list[str] = Field(default_factory=list, max_length=100)
    strategy_artifact_id: UUID | None = None
    copy_artifact_id: UUID | None = None
    edit_plan_artifact_id: UUID | None = None


class RubricFinding(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    dimension: RubricDimension
    score: int | None = Field(default=None, ge=0, le=2)
    reason: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)
    fixes: list[str] = Field(default_factory=list, max_length=30)


class DraftIssue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    severity: Literal["critical", "warning", "info"]
    message: str = Field(min_length=1, max_length=2000)
    suggested_fix: str | None = Field(default=None, max_length=2000)


class DraftEvaluation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1"] = "1"
    rubric: list[RubricFinding] = Field(min_length=7, max_length=7)
    issues: list[DraftIssue] = Field(default_factory=list, max_length=200)
    paid_ad_checks: list[DraftIssue] = Field(default_factory=list, max_length=100)
    overall_status: Literal["ready_for_revision", "blocked", "review_required"]
    warnings: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_rubric_dimensions(self) -> DraftEvaluation:
        expected = RUBRIC_DIMENSIONS
        actual = {finding.dimension for finding in self.rubric}
        if actual != expected:
            raise ValueError("Rubric must contain each of the seven dimensions once.")
        return self


class DraftEvaluationService(Protocol):
    async def evaluate_draft(self, draft: EvaluationDraftInput) -> DraftEvaluation: ...


async def evaluate_draft(
    draft: EvaluationDraftInput,
    *,
    evaluator: DraftEvaluationService,
) -> DraftEvaluation:
    """Run advisory evaluation and apply deterministic claim/disclaimer gates.

    This function is independent of graph state and persistence. It accepts a
    provider adapter so structured model output is validated by Pydantic; it
    adds deterministic blockers that must not be delegated to the model.
    """
    result = await evaluator.evaluate_draft(draft)
    issues = list(result.issues)
    issues.extend(
        DraftIssue(
            code="required_copy_missing",
            severity="critical",
            message=f"Required copy field is missing: {field}.",
        )
        for field, value in (
            ("headline", draft.headline),
            ("body", draft.body),
            ("call_to_action", draft.call_to_action),
        )
        if not value.strip()
    )
    issues.extend(
        DraftIssue(
            code="mandatory_disclaimer_missing",
            severity="critical",
            message="A mandatory disclaimer is missing from the generated copy.",
            suggested_fix=disclaimer,
        )
        for disclaimer in draft.mandatory_disclaimers
        if disclaimer not in draft.body
    )
    issues.extend(
        DraftIssue(
            code="unapproved_claim_reference",
            severity="critical",
            message=f"Copy references a claim that is not approved: {claim_id}.",
        )
        for claim_id in sorted(
            set(draft.referenced_claim_ids) - set(draft.approved_claim_ids)
        )
    )
    issues.extend(
        DraftIssue(
            code="prohibited_copy_pattern",
            severity="critical",
            message="Generated copy contains prohibited brand content.",
            suggested_fix=pattern,
        )
        for pattern in draft.prohibited_content
        if pattern and pattern.casefold() in draft.body.casefold()
    )
    issues.extend(
        DraftIssue(
            code="unverified_placement",
            severity="warning",
            message="Placement constraints are unverified; this draft cannot be called placement-ready.",
        )
        for _ in [0]
        if draft.placement_status != "verified"
    )
    issues.extend(
        DraftIssue(
            code="critical_draft_issue",
            severity="critical",
            message=issue,
        )
        for issue in draft.critical_issues
    )

    issues.extend(
        DraftIssue(
            code="confirmed_cultural_prohibition",
            severity="critical",
            message=f"Draft contains a confirmed cultural prohibition: {pattern}.",
            suggested_fix="Remove or rephrase the flagged expression.",
        )
        for pattern in draft.cultural_prohibitions
        if pattern
        and pattern.casefold()
        in f"{draft.headline}\n{draft.body}\n{draft.call_to_action}".casefold()
    )

    status: Literal["ready_for_revision", "blocked", "review_required"]
    if (
        any(issue.severity == "critical" for issue in issues)
        or draft.cultural_risk_status == "blocked"
    ):
        status = "blocked"
    elif (
        draft.placement_status != "verified"
        or draft.cultural_risk_status == "review_required"
        or draft.calendar_fit_status
        in {"review_required", "conflict_detected", "unknown"}
        or any(finding.score is None for finding in result.rubric)
    ):
        status = "review_required"
    else:
        status = "ready_for_revision"
    return result.model_copy(update={"issues": issues, "overall_status": status})
