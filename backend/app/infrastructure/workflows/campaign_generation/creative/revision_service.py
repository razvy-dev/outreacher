"""N18 helpers: issue dispositions and the preserved original/revised record."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from app.infrastructure.workflows.campaign_generation.nodes.draft_localized_copy import (
    LocalizedCopyDraft,
)
from app.infrastructure.workflows.campaign_generation.nodes.evaluate_draft import (
    DraftEvaluation,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_video_edit import (
    VideoEditPlan,
)
from app.infrastructure.workflows.campaign_generation.nodes.revise_draft_once import (
    RevisionIssue,
    RevisionResult,
)

Disposition = Literal["fixed", "unresolved", "accepted_warning"]


def dispositions(
    original: DraftEvaluation, revised: DraftEvaluation | None
) -> list[RevisionIssue]:
    revised_codes = (
        {i.code for i in (*revised.issues, *revised.paid_ad_checks)}
        if revised
        else set()
    )
    revised_scores = {f.dimension: f.score for f in revised.rubric} if revised else {}
    result: list[RevisionIssue] = []
    disposition: Disposition
    for issue in (*original.issues, *original.paid_ad_checks):
        if revised is None:
            disposition, why = "unresolved", "No revised draft was produced."
        elif issue.code not in revised_codes:
            disposition, why = (
                "fixed",
                "The issue is absent from the re-evaluation of the revision.",
            )
        elif issue.severity == "critical":
            disposition, why = (
                "unresolved",
                "The re-evaluation still reports this critical issue.",
            )
        else:
            disposition, why = (
                "accepted_warning",
                "Non-critical issue remains after the single revision.",
            )
        result.append(
            RevisionIssue(
                code=issue.code,
                severity=issue.severity,
                message=issue.message,
                disposition=disposition,
                rationale=why,
            )
        )
    original_codes = {i.code for i in (*original.issues, *original.paid_ad_checks)}
    for issue in (*revised.issues, *revised.paid_ad_checks) if revised else ():
        if issue.code in original_codes or issue.severity == "info":
            continue
        result.append(
            RevisionIssue(
                code=issue.code,
                severity=issue.severity,
                message=issue.message,
                disposition="unresolved",
                rationale="New issue reported by the re-evaluation of the revision.",
            )
        )
    for finding in original.rubric:
        if finding.score is None or finding.score >= 2:
            continue
        after = revised_scores.get(finding.dimension)
        improved = after is not None and after > finding.score
        result.append(
            RevisionIssue(
                code=f"rubric_{finding.dimension}"[:64],
                severity="warning",
                message=f"{finding.dimension} scored {finding.score}/2: {finding.reason}"[
                    :2000
                ],
                disposition="fixed" if improved else "unresolved",
                rationale=(
                    f"Re-evaluation score {after}/2."
                    if after is not None
                    else "Dimension could not be re-assessed."
                ),
            )
        )
    return result[:200]


def revision_record(
    *,
    status: str,
    original_copy: dict[str, Any],
    original_edit: dict[str, Any],
    original_evaluation: dict[str, Any],
    revised_copy: dict[str, Any] | None,
    revised_edit: dict[str, Any] | None,
    revised_evaluation: DraftEvaluation | None,
    issues: list[RevisionIssue],
    warnings: list[str],
    original_copy_artifact_id: UUID | None,
    original_edit_artifact_id: UUID | None,
    revised_copy_artifact_id: UUID | None,
    revised_edit_artifact_id: UUID | None,
) -> RevisionResult:
    def plan(edit: dict[str, Any] | None) -> VideoEditPlan | None:
        raw = (edit or {}).get("video_edit_plan")
        return VideoEditPlan.model_validate(raw) if isinstance(raw, dict) else None

    return RevisionResult(
        status="blocked" if status == "blocked" else "revised",
        revision_count=1,
        original_copy=LocalizedCopyDraft.model_validate(original_copy["copy"]),
        original_edit_plan=plan(original_edit),
        original_evaluation=DraftEvaluation.model_validate(original_evaluation),
        revised_copy=(
            LocalizedCopyDraft.model_validate(revised_copy["copy"])
            if revised_copy
            else None
        ),
        revised_edit_plan=plan(revised_edit),
        revised_evaluation=revised_evaluation,
        issues=issues,
        warnings=[w[:500] for w in warnings][:100],
        original_copy_artifact_id=original_copy_artifact_id,
        original_edit_plan_artifact_id=original_edit_artifact_id,
        revised_copy_artifact_id=revised_copy_artifact_id,
        revised_edit_plan_artifact_id=revised_edit_artifact_id,
    )
