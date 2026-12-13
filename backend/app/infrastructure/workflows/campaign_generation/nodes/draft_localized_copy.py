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
    claim_qualifiers: dict[str, str] = Field(default_factory=dict, max_length=100)
    offer_boundaries: list[str] = Field(default_factory=list, max_length=100)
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


def meaning_preserved(required: str, copy_text: str) -> bool:
    """Bounded qualifier/boundary heuristic tolerant of translation.

    Exact source-language substring matching is impossible after localization.
    Numeric values, URLs and currencies must survive exactly; for the remaining
    words a modest token overlap is enough for the deterministic gate, while the
    semantic evaluator still reviews meaning.
    """
    import re

    required_text = " ".join(required.split()).casefold()
    haystack = copy_text.casefold()
    if not required_text:
        return True
    if required_text in haystack:
        return True
    numbers = re.findall(r"\d+(?:[.,]\d+)?", required_text)
    if numbers and not all(number in haystack for number in numbers):
        return False
    urls = re.findall(r"(?:https?://)?(?:www\.)?[a-z0-9.-]+\.[a-z]{2,}", required_text)
    if urls and not all(url.rstrip(".,;!") in haystack for url in urls):
        return False
    words = [
        word
        for word in re.findall(r"[\w-]+", required_text)
        if len(word) > 3 and not word.isdigit()
    ]
    if not words:
        return bool(numbers or urls)
    overlap = sum(1 for word in words if word in haystack) / len(words)
    return overlap >= 0.34 or bool(numbers and all(n in haystack for n in numbers))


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

    copy_text = "\n".join(
        (
            draft.headline,
            draft.body,
            draft.call_to_action,
            *draft.disclaimer_texts,
        )
    ).casefold()
    for claim_id in draft.approved_claim_ids:
        qualifier = context.claim_qualifiers.get(claim_id)
        if qualifier and not meaning_preserved(qualifier, copy_text):
            issues.append(
                CopyValidationIssue(
                    code="claim_qualifier_missing",
                    severity="critical",
                    message=f"Approved claim {claim_id} is used without preserving its qualifier.",
                )
            )
    for boundary in context.offer_boundaries:
        if boundary and not meaning_preserved(boundary, copy_text):
            issues.append(
                CopyValidationIssue(
                    code="offer_boundary_missing",
                    severity="critical",
                    message=f"Approved offer boundary is missing or altered: {boundary[:300]}.",
                )
            )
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
