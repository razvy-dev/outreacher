"""N18: allow one bounded copy/edit-plan revision and retain both versions."""

from __future__ import annotations

from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.workflows.campaign_generation.nodes.draft_localized_copy import (
    ApprovedCopyContext,
    CopyDraftingService,
    LocalizedCopyDraft,
    ValidatedLocalizedCopy,
    draft_localized_copy,
)
from app.infrastructure.workflows.campaign_generation.nodes.evaluate_draft import (
    DraftEvaluation,
    DraftEvaluationService,
    EvaluationDraftInput,
    evaluate_draft,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_video_edit import (
    EditPlanContext,
    EditPlanDraftingService,
    ValidatedVideoEditPlan,
    VideoEditPlan,
    plan_video_edit,
)


class RevisionIssue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    severity: Literal["critical", "warning", "info"]
    message: str = Field(min_length=1, max_length=2000)
    disposition: Literal["fixed", "unresolved", "accepted_warning"]
    rationale: str = Field(min_length=1, max_length=2000)


class RevisionResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["not_needed", "revised", "blocked"]
    revision_count: int = Field(ge=0, le=1)
    original_copy: LocalizedCopyDraft
    original_edit_plan: VideoEditPlan | None = None
    original_evaluation: DraftEvaluation
    revised_copy: LocalizedCopyDraft | None = None
    revised_edit_plan: VideoEditPlan | None = None
    revised_evaluation: DraftEvaluation | None = None
    issues: list[RevisionIssue] = Field(default_factory=list, max_length=200)
    warnings: list[str] = Field(default_factory=list, max_length=100)
    original_copy_artifact_id: UUID | None = None
    original_edit_plan_artifact_id: UUID | None = None
    revised_copy_artifact_id: UUID | None = None
    revised_edit_plan_artifact_id: UUID | None = None


class RevisionServices(Protocol):
    async def persist_revised_copy(
        self,
        copy: LocalizedCopyDraft,
        *,
        context: ApprovedCopyContext,
    ) -> UUID: ...

    def build_evaluation_input(
        self,
        copy: LocalizedCopyDraft,
        edit_plan: VideoEditPlan | None,
        evaluation_context: EvaluationDraftInput,
        *,
        copy_artifact_id: UUID | None,
    ) -> EvaluationDraftInput: ...

    def build_edit_plan_context(
        self,
        copy_artifact_id: UUID,
        base_context: EditPlanContext,
    ) -> EditPlanContext: ...

    def build_revision_issue_dispositions(
        self,
        original: DraftEvaluation,
        revised: DraftEvaluation,
    ) -> list[RevisionIssue]: ...


def _needs_revision(evaluation: DraftEvaluation) -> bool:
    return any(
        finding.score is None or finding.score < 2 for finding in evaluation.rubric
    ) or any(
        issue.severity == "critical"
        for issue in (*evaluation.issues, *evaluation.paid_ad_checks)
    )


async def revise_draft_once(
    *,
    copy: ValidatedLocalizedCopy,
    edit_plan: ValidatedVideoEditPlan | None,
    copy_context: ApprovedCopyContext,
    edit_context: EditPlanContext | None,
    evaluation_context: EvaluationDraftInput,
    revision_service: RevisionServices,
    drafter: CopyDraftingService,
    planner: EditPlanDraftingService | None,
    evaluator: DraftEvaluationService,
    revision_count: int = 0,
    original_copy_artifact_id: UUID | None = None,
    original_edit_plan_artifact_id: UUID | None = None,
) -> RevisionResult:
    """Evaluate once, revise at most once, then retain both evaluations.

    No path loops back into this function. Artifact persistence is intentionally
    delegated to the integrating workflow after it receives this full result.
    """
    if revision_count not in {0, 1}:
        raise ValueError("Draft revision limit is one.")
    original_copy = copy.draft
    original_plan = edit_plan.plan if edit_plan else None
    initial_input = revision_service.build_evaluation_input(
        original_copy,
        original_plan,
        evaluation_context,
        copy_artifact_id=original_copy_artifact_id,
    )
    original_eval_result = await evaluate_draft(initial_input, evaluator=evaluator)
    original_eval = DraftEvaluation.model_validate(original_eval_result.model_dump())
    if not _needs_revision(original_eval) or revision_count == 1:
        status: Literal["not_needed", "revised", "blocked"] = (
            "blocked"
            if any(
                issue.severity == "critical"
                for issue in (*original_eval.issues, *original_eval.paid_ad_checks)
            )
            else "not_needed"
        )
        return RevisionResult(
            status=status,
            revision_count=revision_count,
            original_copy=original_copy,
            original_edit_plan=original_plan,
            original_evaluation=original_eval,
            issues=[
                RevisionIssue(
                    code=issue.code,
                    severity=issue.severity,
                    message=issue.message,
                    disposition="unresolved",
                    rationale="No revision is available at this stage.",
                )
                for issue in (*original_eval.issues, *original_eval.paid_ad_checks)
            ],
            original_copy_artifact_id=original_copy_artifact_id,
            original_edit_plan_artifact_id=original_edit_plan_artifact_id,
        )

    previous_issues = [
        f"{item.dimension}: {item.reason}; fixes: {'; '.join(item.fixes)}"
        for item in original_eval.rubric
        if item.score is None or item.score < 2
    ]
    previous_issues.extend(
        f"{issue.code}: {issue.message}"
        for issue in (*original_eval.issues, *original_eval.paid_ad_checks)
    )
    revised_copy_result = await draft_localized_copy(
        copy_context,
        drafter=drafter,
        previous_issues=previous_issues,
    )
    revised_copy = revised_copy_result.draft
    revised_copy_artifact_id = await revision_service.persist_revised_copy(
        revised_copy,
        context=copy_context,
    )

    revised_plan_result: ValidatedVideoEditPlan | None = None
    revised_plan = original_plan
    if edit_context is not None:
        if planner is None:
            raise ValueError("An edit-plan planner is required for video revisions.")
        revised_plan_context = revision_service.build_edit_plan_context(
            revised_copy_artifact_id,
            edit_context,
        )
        revised_plan_result = await plan_video_edit(
            revised_plan_context,
            planner=planner,
        )
        revised_plan = revised_plan_result.plan

    revised_input = revision_service.build_evaluation_input(
        revised_copy,
        revised_plan,
        evaluation_context,
        copy_artifact_id=revised_copy_artifact_id,
    )
    revised_eval_result = await evaluate_draft(revised_input, evaluator=evaluator)
    revised_eval = DraftEvaluation.model_validate(revised_eval_result.model_dump())
    issues = revision_service.build_revision_issue_dispositions(
        original_eval,
        revised_eval,
    )
    critical_remaining = any(
        issue.severity == "critical" and issue.disposition == "unresolved"
        for issue in issues
    ) or any(
        issue.severity == "critical"
        for issue in (*revised_eval.issues, *revised_eval.paid_ad_checks)
    )
    return RevisionResult(
        status="blocked" if critical_remaining else "revised",
        revision_count=1,
        original_copy=original_copy,
        original_edit_plan=original_plan,
        original_evaluation=original_eval,
        revised_copy=revised_copy,
        revised_edit_plan=revised_plan,
        revised_evaluation=revised_eval,
        issues=issues,
        original_copy_artifact_id=original_copy_artifact_id,
        original_edit_plan_artifact_id=original_edit_plan_artifact_id,
        revised_copy_artifact_id=revised_copy_artifact_id,
        revised_edit_plan_artifact_id=None,
        warnings=revised_copy_result.draft.warnings,
    )
