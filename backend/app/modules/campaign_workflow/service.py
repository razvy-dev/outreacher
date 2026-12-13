"""Read models and authorized human approvals for campaign workflow runs.

Approvals are only recorded here, from an authenticated user request, through
``WorkflowPersistence.record_human_approval``. Graph nodes receive the read-only
``WorkflowGateStore`` helpers and never call the approval mutation.
"""

import uuid
from typing import Any

from sqlmodel import Session, col, select

from app.core.exceptions import AppError
from app.infrastructure.tasks.campaign_outbox import add_run_resume
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowApproval,
    CampaignWorkflowArtifact,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistence,
)
from app.modules.campaign_workflow.schemas import (
    CampaignWorkflowApprovalCreate,
    CampaignWorkflowApprovalPublic,
    CampaignWorkflowArtifactPublic,
    CampaignWorkflowAttemptPublic,
    CampaignWorkflowRunDetail,
    CampaignWorkflowRunsPublic,
    CampaignWorkflowRunSummary,
    WorkflowGate,
    WorkflowPendingGatePublic,
    WorkflowSafeError,
)
from app.modules.organization.models import Organization
from app.modules.users.models import User

# Gate -> node ids whose artifact the gate reviews, in preference order.
GATE_NODES: dict[str, tuple[str, ...]] = {
    "strategy": ("N12",),
    "final_output": ("N24", "N21"),
}
# New prototype runs advance automatically. Historical approval records remain
# readable, but no gate is exposed as pending in the workflow UI.
GATES: tuple[WorkflowGate, ...] = ()


class WorkflowGateStore(WorkflowPersistence):
    """Shared persistence plus read-only gate lookups used by API and gate nodes."""

    def get_run_artifact(
        self, run_id: uuid.UUID, artifact_id: uuid.UUID
    ) -> CampaignWorkflowArtifact | None:
        artifact = self.session.get(CampaignWorkflowArtifact, artifact_id)
        if artifact is None or artifact.run_id != run_id:
            return None
        return artifact

    def current_gate_artifact(
        self, run_id: uuid.UUID, gate: str
    ) -> CampaignWorkflowArtifact | None:
        """Latest artifact version under review for a gate (N24 before N21)."""
        for node_id in GATE_NODES.get(gate, ()):
            artifact = self.session.exec(
                select(CampaignWorkflowArtifact)
                .where(
                    col(CampaignWorkflowArtifact.run_id) == run_id,
                    col(CampaignWorkflowArtifact.node_id) == node_id,
                )
                .order_by(
                    col(CampaignWorkflowArtifact.created_at).desc(),
                    col(CampaignWorkflowArtifact.id).desc(),
                )
            ).first()
            if artifact is not None:
                return artifact
        return None

    def latest_gate_decision(
        self, *, run_id: uuid.UUID, artifact: CampaignWorkflowArtifact, gate: str
    ) -> CampaignWorkflowApproval | None:
        """Latest human decision bound to the artifact's exact current hash."""
        return self.session.exec(
            select(CampaignWorkflowApproval)
            .where(
                col(CampaignWorkflowApproval.run_id) == run_id,
                col(CampaignWorkflowApproval.artifact_id) == artifact.id,
                col(CampaignWorkflowApproval.gate) == gate,
                col(CampaignWorkflowApproval.artifact_hash) == artifact.output_hash,
            )
            .order_by(
                col(CampaignWorkflowApproval.created_at).desc(),
                col(CampaignWorkflowApproval.id).desc(),
            )
        ).first()

    def list_approvals(self, run_id: uuid.UUID) -> list[CampaignWorkflowApproval]:
        return list(
            self.session.exec(
                select(CampaignWorkflowApproval)
                .where(col(CampaignWorkflowApproval.run_id) == run_id)
                .order_by(col(CampaignWorkflowApproval.created_at))
            ).all()
        )


class CampaignWorkflowService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.store = WorkflowGateStore(session)

    def list_runs(
        self, campaign_id: uuid.UUID, organization: Organization
    ) -> CampaignWorkflowRunsPublic:
        runs = self.session.exec(
            select(CampaignWorkflowRun)
            .where(
                col(CampaignWorkflowRun.organization_id) == organization.id,
                col(CampaignWorkflowRun.campaign_id) == campaign_id,
            )
            .order_by(col(CampaignWorkflowRun.created_at).desc())
        ).all()
        data = [self._to_summary(run) for run in runs]
        return CampaignWorkflowRunsPublic(data=data, count=len(data))

    def get_run_detail(
        self, run_id: uuid.UUID, organization: Organization
    ) -> CampaignWorkflowRunDetail:
        run = self._get_owned_run(run_id, organization)
        summary = self._to_summary(run)
        return CampaignWorkflowRunDetail(
            **summary.model_dump(),
            attempts=[
                _attempt_public(item) for item in self.store.list_attempts(run.id)
            ],
            artifacts=[
                CampaignWorkflowArtifactPublic.model_validate(
                    item, from_attributes=True
                )
                for item in self.store.list_artifacts(run.id)
            ],
            approvals=[
                _approval_public(item) for item in self.store.list_approvals(run.id)
            ],
        )

    def record_approval(
        self,
        run_id: uuid.UUID,
        data: CampaignWorkflowApprovalCreate,
        organization: Organization,
        current_user: User,
    ) -> CampaignWorkflowApprovalPublic:
        run = self._get_owned_run(run_id, organization)
        rationale = (data.rationale or "").strip() or None
        if data.decision == "rejected" and rationale is None:
            raise AppError(
                422,
                "approval_rationale_required",
                "A rationale is required when rejecting.",
            )
        artifact = self.store.get_run_artifact(run.id, data.artifact_id)
        if artifact is None:
            raise AppError(
                404, "workflow_artifact_not_found", "Workflow artifact not found."
            )
        if artifact.node_id not in GATE_NODES[data.gate]:
            raise AppError(
                409,
                "approval_artifact_mismatch",
                "Artifact is not valid for this approval gate.",
            )
        if data.artifact_hash != artifact.output_hash:
            raise AppError(
                409,
                "stale_artifact_hash",
                "The reviewed artifact hash does not match the stored artifact.",
            )
        current = self.store.current_gate_artifact(run.id, data.gate)
        if current is None or current.id != artifact.id:
            raise AppError(
                409,
                "stale_artifact_version",
                "A newer artifact version exists for this gate; review it instead.",
            )
        if data.gate == "final_output":
            self._require_strategy_approved(run.id)
        existing = self.store.latest_gate_decision(
            run_id=run.id, artifact=artifact, gate=data.gate
        )
        # An approval is final for its exact version (the graph may have moved
        # on); a rejection can be superseded by a later decision on the same hash.
        if existing is not None and existing.decision == "approved":
            raise AppError(
                409,
                "approval_already_decided",
                "This artifact version is already approved.",
            )

        def enqueue_resume(recorded: CampaignWorkflowApproval) -> None:
            # Approvals resume the paused run through the durable outbox,
            # committed atomically with the decision. Rejections do not resume:
            # the run stays PAUSED until a later decision on a version.
            if recorded.decision == "approved":
                add_run_resume(self.session, run=run, approval_id=recorded.id)

        approval = self.store.record_human_approval(
            run_id=run.id,
            artifact_id=artifact.id,
            gate=data.gate,
            decision=data.decision,
            user_id=current_user.id,
            rationale=rationale,
            on_recorded=enqueue_resume,
        )
        return _approval_public(approval)

    def _require_strategy_approved(self, run_id: uuid.UUID) -> None:
        """Final review cannot bypass the strategy gate for the current N12."""
        strategy = self.store.current_gate_artifact(run_id, "strategy")
        decision = (
            self.store.latest_gate_decision(
                run_id=run_id, artifact=strategy, gate="strategy"
            )
            if strategy is not None
            else None
        )
        if decision is None or decision.decision != "approved":
            raise AppError(
                409,
                "strategy_approval_required",
                "Approve the current strategy before the final output.",
            )

    def _get_owned_run(
        self, run_id: uuid.UUID, organization: Organization
    ) -> CampaignWorkflowRun:
        run = self.session.get(CampaignWorkflowRun, run_id)
        if run is None or run.organization_id != organization.id:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        return run

    def _pending_gates(self, run_id: uuid.UUID) -> list[WorkflowPendingGatePublic]:
        pending: list[WorkflowPendingGatePublic] = []
        for gate in GATES:
            artifact = self.store.current_gate_artifact(run_id, gate)
            if artifact is None:
                continue
            decision = self.store.latest_gate_decision(
                run_id=run_id, artifact=artifact, gate=gate
            )
            if decision is not None and decision.decision == "approved":
                continue
            pending.append(
                WorkflowPendingGatePublic(
                    gate=gate,
                    node_id=artifact.node_id,
                    artifact_id=artifact.id,
                    artifact_hash=artifact.output_hash,
                    latest_decision="rejected" if decision is not None else None,
                )
            )
        return pending

    def _to_summary(self, run: CampaignWorkflowRun) -> CampaignWorkflowRunSummary:
        return CampaignWorkflowRunSummary(
            id=run.id,
            campaign_id=run.campaign_id,
            generation_id=run.generation_id,
            country_code=run.country_code,
            status=run.status,
            config_version=run.config_version,
            pending_gates=self._pending_gates(run.id),
            started_at=run.started_at,
            finished_at=run.finished_at,
            created_at=run.created_at,
        )


def _safe_error(error: dict[str, Any] | None) -> WorkflowSafeError | None:
    if not error:
        return None
    return WorkflowSafeError(
        code=str(error.get("code", "unknown"))[:64],
        message=str(error.get("message", ""))[:500],
    )


def _attempt_public(attempt: CampaignWorkflowAttempt) -> CampaignWorkflowAttemptPublic:
    return CampaignWorkflowAttemptPublic(
        id=attempt.id,
        node_id=attempt.node_id,
        attempt=attempt.attempt,
        status=attempt.status,
        input_hash=attempt.input_hash,
        output_hash=attempt.output_hash,
        input_artifact_ids=attempt.input_artifact_ids,
        output_artifact_ids=attempt.output_artifact_ids,
        provider=attempt.provider,
        model_version=attempt.model_version,
        service_version=attempt.service_version,
        prompt_id=attempt.prompt_id,
        prompt_hash=attempt.prompt_hash,
        usage=attempt.usage,
        error=_safe_error(attempt.error),
        started_at=attempt.started_at,
        finished_at=attempt.finished_at,
        elapsed_ms=attempt.elapsed_ms,
    )


def _approval_public(
    approval: CampaignWorkflowApproval,
) -> CampaignWorkflowApprovalPublic:
    return CampaignWorkflowApprovalPublic.model_validate(approval, from_attributes=True)
