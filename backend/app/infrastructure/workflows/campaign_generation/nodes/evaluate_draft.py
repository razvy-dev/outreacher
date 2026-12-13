"""N17: validate and score a campaign draft against the fixed quality rubric."""

from __future__ import annotations

import re
from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.infrastructure.workflows.campaign_generation.nodes.draft_localized_copy import (
    meaning_preserved,
)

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
    on_screen_hook: str = Field(default="", max_length=500)
    caption_lines: list[str] = Field(default_factory=list, max_length=30)
    disclaimer_texts: list[str] = Field(default_factory=list, max_length=30)
    positioning: str = Field(default="", max_length=2000)
    offer: str = Field(default="", max_length=2000)
    proof: list[str] = Field(default_factory=list, max_length=30)
    brand_constraints: list[str] = Field(default_factory=list, max_length=50)
    brand_examples: list[str] = Field(default_factory=list, max_length=50)
    mandatory_disclaimers: list[str] = Field(default_factory=list, max_length=30)
    prohibited_content: list[str] = Field(default_factory=list, max_length=100)
    approved_claim_ids: list[str] = Field(default_factory=list, max_length=100)
    referenced_claim_ids: list[str] = Field(default_factory=list, max_length=100)
    copy_evidence_ids: list[str] = Field(default_factory=list, max_length=100)
    claim_qualifiers: dict[str, str] = Field(default_factory=dict, max_length=100)
    offer_boundaries: list[str] = Field(default_factory=list, max_length=100)
    unresolved_claims: list[str] = Field(default_factory=list, max_length=100)
    visual_scene_evidence: list[dict[str, object]] = Field(
        default_factory=list, max_length=120
    )
    voiceover_text: str = Field(default="", max_length=4000)
    voiceover_required: bool = False
    voiceover_estimated_ms: int | None = Field(default=None, ge=0)
    voiceover_budget_ms: int | None = Field(default=None, ge=0)
    voiceover_within_budget: bool | None = None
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


def _copy_text(draft: EvaluationDraftInput) -> str:
    return "\n".join(
        (
            draft.headline,
            draft.body,
            draft.call_to_action,
            draft.on_screen_hook,
            *draft.caption_lines,
            *draft.disclaimer_texts,
            draft.voiceover_text,
        )
    ).casefold()


def _unresolved_markers(claim: str) -> list[str]:
    markers = set(re.findall(r"\d+(?:[.,]\d+)?", claim))
    for match in re.findall(r"\b[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)+\b", claim):
        if len(match) >= 4:
            markers.add(match.casefold())
    return sorted(markers)[:20]


def _visual_reference(text: str) -> bool:
    return bool(
        re.search(
            r"\b(watch|see|look|as shown|shown here|demonstrat\w*|before and after)\b",
            text.casefold(),
        )
    )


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
    copy_text = _copy_text(draft)
    issues.extend(
        DraftIssue(
            code="mandatory_disclaimer_missing",
            severity="critical",
            message="A mandatory disclaimer is missing from the generated copy.",
            suggested_fix=disclaimer,
        )
        for disclaimer in draft.mandatory_disclaimers
        if disclaimer.casefold() not in copy_text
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
        if pattern and pattern.casefold() in copy_text
    )
    issues.extend(
        DraftIssue(
            code="claim_qualifier_missing",
            severity="critical",
            message=f"Approved claim {claim_id} is used without preserving its qualifier.",
            suggested_fix=qualifier,
        )
        for claim_id, qualifier in draft.claim_qualifiers.items()
        if claim_id in draft.referenced_claim_ids
        and not meaning_preserved(qualifier, copy_text)
    )
    issues.extend(
        DraftIssue(
            code="offer_boundary_missing",
            severity="critical",
            message=f"Copy/CTA does not preserve the approved offer boundary: {boundary[:300]}.",
            suggested_fix=boundary,
        )
        for boundary in draft.offer_boundaries
        if boundary and not meaning_preserved(boundary, copy_text)
    )
    # Markers that are also part of the approved grounding (offer, offer
    # boundaries, first-party product facts, claim qualifiers) are not
    # unresolved: e.g. "only 'from 189 EUR' is approved" must not block "189".
    approved_grounding = " ".join(
        [
            draft.offer,
            *draft.offer_boundaries,
            *draft.landing_page_facts,
            *draft.claim_qualifiers.values(),
        ]
    ).casefold()
    unresolved_hits = sorted(
        {
            marker
            for claim in draft.unresolved_claims
            for marker in _unresolved_markers(claim)
            if marker and marker in copy_text and marker not in approved_grounding
        }
    )
    issues.extend(
        DraftIssue(
            code="unresolved_claim_asserted",
            severity="critical",
            message=f"Copy appears to assert an unresolved/unapproved claim marker: {marker}.",
        )
        for marker in unresolved_hits[:20]
    )
    if draft.voiceover_required and not draft.voiceover_text.strip():
        issues.append(
            DraftIssue(
                code="localized_voiceover_missing",
                severity="critical",
                message="The video draft has no localized voiceover script; captions alone are not a completed localized voiceover.",
            )
        )
    if draft.voiceover_within_budget is False:
        issues.append(
            DraftIssue(
                code="voiceover_duration_unresolved",
                severity="critical",
                message=(
                    "The localized voiceover does not fit its speech-duration budget "
                    f"({draft.voiceover_estimated_ms} ms estimated vs {draft.voiceover_budget_ms} ms budget)."
                ),
                suggested_fix="Shorten the localized voiceover or revise the edit duration before rendering.",
            )
        )
    visual_statuses = [
        str(item.get("status") or "")
        for item in draft.visual_scene_evidence
        if isinstance(item, dict)
    ]
    visual_cited = any(
        str(item).startswith("vis-") for item in draft.copy_evidence_ids
    )
    if (
        visual_statuses
        and not any(status == "observed" for status in visual_statuses)
        and (visual_cited or _visual_reference(copy_text))
    ):
        issues.append(
            DraftIssue(
                code="visual_evidence_missing",
                severity="warning",
                message="Copy/voiceover refers to visible demonstration evidence, but no source scene has observed visual evidence.",
                suggested_fix="Remove the visual-dependent wording or inspect the source video before approving it.",
            )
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
