"""N14: draft and deterministically validate localized campaign copy."""

from __future__ import annotations

from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ApprovedCopyContext(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    strategy_artifact_id: UUID
    strategy_hash: str = Field(min_length=64, max_length=64)
    target_language_code: str = Field(min_length=2, max_length=8)
    approved_claim_ids: list[str] = Field(default_factory=list, max_length=100)
    mandatory_disclaimers: list[str] = Field(default_factory=list, max_length=30)
    prohibited_content: list[str] = Field(default_factory=list, max_length=100)
    approved_offer: str = Field(min_length=1, max_length=2000)
    brand_constraints: list[str] = Field(default_factory=list, max_length=50)
    evidence_ids: list[str] = Field(default_factory=list, max_length=100)


class LocalizedCopyDraft(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1"] = "1"
    target_language_code: str = Field(min_length=2, max_length=8)
    headline: str = Field(min_length=1, max_length=1000)
    body: str = Field(min_length=1, max_length=10000)
    call_to_action: str = Field(min_length=1, max_length=1000)
    rationale: str = Field(min_length=1, max_length=3000)
    approved_claim_ids: list[str] = Field(default_factory=list, max_length=100)
    disclaimer_texts: list[str] = Field(default_factory=list, max_length=30)
    evidence_ids: list[str] = Field(default_factory=list, max_length=100)
    warnings: list[str] = Field(default_factory=list, max_length=100)


class CopyDraftingService(Protocol):
    async def draft_localized_copy(
        self,
        context: ApprovedCopyContext,
        *,
        previous_issues: list[str] | None = None,
    ) -> LocalizedCopyDraft: ...


class CopyValidationIssue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    severity: Literal["critical", "warning"]
    message: str = Field(min_length=1, max_length=2000)


class ValidatedLocalizedCopy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    draft: LocalizedCopyDraft
    issues: list[CopyValidationIssue] = Field(default_factory=list, max_length=200)
    status: Literal["valid", "blocked", "review_required"]


class CopyValidationError(ValueError):
    """The provider returned copy that violates an invariant or approved context."""

    def __init__(self, result: ValidatedLocalizedCopy) -> None:
        super().__init__("Localized copy failed deterministic validation.")
        self.result = result


def validate_localized_copy(
    context: ApprovedCopyContext,
    draft: LocalizedCopyDraft,
) -> ValidatedLocalizedCopy:
    issues: list[CopyValidationIssue] = []
    if draft.target_language_code.casefold() != context.target_language_code.casefold():
        issues.append(
            CopyValidationIssue(
                code="target_language_mismatch",
                severity="critical",
                message="Draft language does not match the approved target language.",
            )
        )

    unapproved_claims = sorted(
        set(draft.approved_claim_ids) - set(context.approved_claim_ids)
    )
    for claim_id in unapproved_claims:
        issues.append(
            CopyValidationIssue(
                code="unapproved_claim_reference",
                severity="critical",
                message=f"Draft references a claim outside the approved context: {claim_id}.",
            )
        )

    copy_text = "\n".join((draft.headline, draft.body, draft.call_to_action)).casefold()
    for disclaimer in context.mandatory_disclaimers:
        if disclaimer.casefold() not in copy_text:
            issues.append(
                CopyValidationIssue(
                    code="mandatory_disclaimer_missing",
                    severity="critical",
                    message="A mandatory disclaimer is missing from the localized copy.",
                )
            )
    for prohibited in context.prohibited_content:
        if prohibited and prohibited.casefold() in copy_text:
            issues.append(
                CopyValidationIssue(
                    code="prohibited_copy_pattern",
                    severity="critical",
                    message="Localized copy contains prohibited brand content.",
                )
            )

    unresolved_evidence = sorted(set(draft.evidence_ids) - set(context.evidence_ids))
    if unresolved_evidence:
        issues.append(
            CopyValidationIssue(
                code="unknown_evidence_reference",
                severity="critical",
                message="Draft references evidence outside the approved strategy context.",
            )
        )
    if not draft.approved_claim_ids and context.approved_claim_ids:
        issues.append(
            CopyValidationIssue(
                code="approved_claims_not_carried_forward",
                severity="warning",
                message="No approved claim references were carried into the copy draft.",
            )
        )

    status: Literal["valid", "blocked", "review_required"]
    if any(issue.severity == "critical" for issue in issues):
        status = "blocked"
    elif draft.warnings or issues:
        status = "review_required"
    else:
        status = "valid"
    return ValidatedLocalizedCopy(draft=draft, issues=issues, status=status)


async def draft_localized_copy(
    context: ApprovedCopyContext,
    *,
    drafter: CopyDraftingService,
    previous_issues: list[str] | None = None,
) -> ValidatedLocalizedCopy:
    """Draft against an exact approved strategy snapshot and enforce invariants."""
    draft = await drafter.draft_localized_copy(
        context,
        previous_issues=previous_issues,
    )
    validated = validate_localized_copy(context, draft)
    if validated.status == "blocked":
        raise CopyValidationError(validated)
    return validated
