"""PostgreSQL persistence for versioned campaign workflow artifacts."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlmodel import Session, col, select

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.models import (
    AttemptStatus,
    CampaignWorkflowApproval,
    CampaignWorkflowArtifact,
    CampaignWorkflowArtifactEvidence,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
    WorkflowStatus,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
)
from app.modules.organization.models import Organization


class WorkflowPersistencePort(Protocol):
    """Persistence contract consumed by individual graph node factories."""

    def get_run(self, run_id: uuid.UUID) -> CampaignWorkflowRun: ...

    def begin_attempt(
        self,
        *,
        run: CampaignWorkflowRun,
        node_id: str,
        input_hash: str,
        input_artifact_ids: list[uuid.UUID] | None = None,
        service_version: str = "1",
    ) -> CampaignWorkflowAttempt: ...

    def save_artifact(
        self,
        *,
        run: CampaignWorkflowRun,
        attempt: CampaignWorkflowAttempt,
        payload: dict[str, Any],
        schema_version: str,
        assets: list[dict[str, Any]] | None = None,
        claims: list[dict[str, Any]] | None = None,
        evidence: list[dict[str, Any]] | None = None,
        warnings: list[str] | None = None,
        provider: str | None = None,
        model_version: str | None = None,
        prompt_id: str | None = None,
        prompt_hash: str | None = None,
        usage: dict[str, Any] | None = None,
    ) -> CampaignWorkflowArtifact: ...

    def fail_attempt(
        self, attempt: CampaignWorkflowAttempt, *, code: str, message: str
    ) -> None: ...

    def has_approval(
        self, *, run_id: uuid.UUID, artifact_id: uuid.UUID, gate: str
    ) -> bool: ...


class WorkflowPersistence:
    """Persists run snapshots, node attempts, and immutable validated outputs."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_or_get_run(
        self, generation_input: CountryGenerationInput
    ) -> CampaignWorkflowRun:
        snapshot = generation_input.model_dump(mode="json")
        input_hash = canonical_hash(snapshot)
        statement = select(CampaignWorkflowRun).where(
            col(CampaignWorkflowRun.generation_id) == generation_input.generation_id,
            col(CampaignWorkflowRun.input_hash) == input_hash,
        )
        run = self.session.exec(statement).first()
        if run is not None:
            return run
        run = CampaignWorkflowRun(
            organization_id=generation_input.organization_id,
            campaign_id=generation_input.campaign_id,
            generation_id=generation_input.generation_id,
            country_code=generation_input.target_country_code,
            input_hash=input_hash,
            snapshot=snapshot,
            status=WorkflowStatus.RUNNING,
        )
        self.session.add(run)
        self.session.commit()
        self.session.refresh(run)
        return run

    def get_run(self, run_id: uuid.UUID) -> CampaignWorkflowRun:
        run = self.session.get(CampaignWorkflowRun, run_id)
        if run is None:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        return run

    def list_artifacts(self, run_id: uuid.UUID) -> list[CampaignWorkflowArtifact]:
        return list(
            self.session.exec(
                select(CampaignWorkflowArtifact)
                .where(col(CampaignWorkflowArtifact.run_id) == run_id)
                .order_by(
                    col(CampaignWorkflowArtifact.created_at),
                    col(CampaignWorkflowArtifact.node_id),
                )
            ).all()
        )

    def list_attempts(self, run_id: uuid.UUID) -> list[CampaignWorkflowAttempt]:
        return list(
            self.session.exec(
                select(CampaignWorkflowAttempt)
                .where(col(CampaignWorkflowAttempt.run_id) == run_id)
                .order_by(
                    col(CampaignWorkflowAttempt.started_at),
                    col(CampaignWorkflowAttempt.node_id),
                    col(CampaignWorkflowAttempt.attempt),
                )
            ).all()
        )

    def begin_attempt(
        self,
        *,
        run: CampaignWorkflowRun,
        node_id: str,
        input_hash: str,
        input_artifact_ids: list[uuid.UUID] | None = None,
        service_version: str = "1",
    ) -> CampaignWorkflowAttempt:
        count_statement = select(CampaignWorkflowAttempt).where(
            col(CampaignWorkflowAttempt.run_id) == run.id,
            col(CampaignWorkflowAttempt.node_id) == node_id,
        )
        attempt_number = len(self.session.exec(count_statement).all()) + 1
        attempt = CampaignWorkflowAttempt(
            run_id=run.id,
            organization_id=run.organization_id,
            campaign_id=run.campaign_id,
            generation_id=run.generation_id,
            country_code=run.country_code,
            node_id=node_id,
            attempt=attempt_number,
            status=AttemptStatus.RUNNING,
            input_hash=input_hash,
            input_artifact_ids=[str(value) for value in (input_artifact_ids or [])],
            service_version=service_version,
        )
        self.session.add(attempt)
        self.session.flush()
        self.session.commit()
        self.session.refresh(attempt)
        return attempt

    def save_artifact(
        self,
        *,
        run: CampaignWorkflowRun,
        attempt: CampaignWorkflowAttempt,
        payload: dict[str, Any],
        schema_version: str,
        assets: list[dict[str, Any]] | None = None,
        claims: list[dict[str, Any]] | None = None,
        evidence: list[dict[str, Any]] | None = None,
        warnings: list[str] | None = None,
        provider: str | None = None,
        model_version: str | None = None,
        prompt_id: str | None = None,
        prompt_hash: str | None = None,
        usage: dict[str, Any] | None = None,
    ) -> CampaignWorkflowArtifact:
        output_hash = canonical_hash(payload)
        artifact = self.session.exec(
            select(CampaignWorkflowArtifact).where(
                col(CampaignWorkflowArtifact.run_id) == run.id,
                col(CampaignWorkflowArtifact.node_id) == attempt.node_id,
                col(CampaignWorkflowArtifact.input_hash) == attempt.input_hash,
                col(CampaignWorkflowArtifact.output_hash) == output_hash,
            )
        ).first()
        if artifact is None:
            artifact = CampaignWorkflowArtifact(
                run_id=run.id,
                organization_id=run.organization_id,
                campaign_id=run.campaign_id,
                generation_id=run.generation_id,
                country_code=run.country_code,
                node_id=attempt.node_id,
                schema_version=schema_version,
                input_hash=attempt.input_hash,
                output_hash=output_hash,
                payload=payload,
                asset_refs=assets or [],
                claims_refs=claims or [],
                evidence_refs=evidence or [],
                warnings=warnings or [],
            )
            self.session.add(artifact)
            self.session.flush()
            for reference in evidence or []:
                reference_kind = str(reference.get("kind", "unknown"))[:32]
                reference_id = str(
                    reference.get("reference_id", reference.get("id", ""))
                )[:128]
                if not reference_id:
                    continue
                self.session.add(
                    CampaignWorkflowArtifactEvidence(
                        artifact_id=artifact.id,
                        organization_id=run.organization_id,
                        reference_kind=reference_kind,
                        reference_id=reference_id,
                        content_hash=reference.get("content_hash"),
                    )
                )
        attempt.output_hash = output_hash
        attempt.output_artifact_ids = [str(artifact.id)]
        attempt.provider = provider
        attempt.model_version = model_version
        attempt.prompt_id = prompt_id
        attempt.prompt_hash = prompt_hash
        attempt.usage = usage or {}
        attempt.status = AttemptStatus.SUCCEEDED
        attempt.finished_at = datetime.now(UTC)
        attempt.elapsed_ms = int(
            (attempt.finished_at - attempt.started_at).total_seconds() * 1000
        )
        self.session.add(attempt)
        self.session.commit()
        self.session.refresh(artifact)
        return artifact

    def record_human_approval(
        self,
        *,
        run_id: uuid.UUID,
        artifact_id: uuid.UUID,
        gate: str,
        decision: str,
        user_id: uuid.UUID,
        rationale: str | None = None,
    ) -> CampaignWorkflowApproval:
        """Record an authorized human decision bound to the exact output hash."""
        run = self.get_run(run_id)
        artifact = self.session.get(CampaignWorkflowArtifact, artifact_id)
        if artifact is None or artifact.run_id != run.id:
            raise AppError(404, "workflow_artifact_not_found", "Workflow artifact not found.")
        organization = self.session.get(Organization, run.organization_id)
        if organization is None or organization.user_id != user_id:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        if decision not in {"approved", "overridden", "rejected"}:
            raise AppError(422, "invalid_approval_decision", "Approval decision is invalid.")
        if gate not in {"strategy", "final_output", "cultural_guardrail", "calendar_guardrail"}:
            raise AppError(422, "invalid_approval_gate", "Approval gate is invalid.")
        expected_nodes = (
            {"N12"}
            if gate == "strategy"
            else {"N21", "N24"}
            if gate == "final_output"
            else {"localize_campaign_guardrails"}
        )
        if artifact.node_id not in expected_nodes:
            raise AppError(409, "approval_artifact_mismatch", "Artifact is not valid for this approval gate.")
        approval = CampaignWorkflowApproval(
            run_id=run.id,
            artifact_id=artifact.id,
            organization_id=run.organization_id,
            campaign_id=run.campaign_id,
            generation_id=run.generation_id,
            country_code=run.country_code,
            artifact_hash=artifact.output_hash,
            gate=gate,
            decision=decision,
            decided_by_user_id=user_id,
            rationale=rationale[:2000] if rationale else None,
        )
        self.session.add(approval)
        run.status = WorkflowStatus.PAUSED
        self.session.add(run)
        self.session.commit()
        self.session.refresh(approval)
        return approval

    def has_approval(self, *, run_id: uuid.UUID, artifact_id: uuid.UUID, gate: str) -> bool:
        artifact = self.session.get(CampaignWorkflowArtifact, artifact_id)
        if artifact is None or artifact.run_id != run_id:
            return False
        statement = (
            select(CampaignWorkflowApproval)
            .where(
                col(CampaignWorkflowApproval.run_id) == run_id,
                col(CampaignWorkflowApproval.artifact_id) == artifact_id,
                col(CampaignWorkflowApproval.gate) == gate,
                col(CampaignWorkflowApproval.artifact_hash) == artifact.output_hash,
            )
            .order_by(col(CampaignWorkflowApproval.created_at).desc())
        )
        latest = self.session.exec(statement).first()
        return latest is not None and latest.decision == "approved"

    def fail_attempt(
        self, attempt: CampaignWorkflowAttempt, *, code: str, message: str
    ) -> None:
        attempt.status = AttemptStatus.FAILED
        attempt.error = {"code": code[:64], "message": message[:500]}
        attempt.finished_at = datetime.now(UTC)
        attempt.elapsed_ms = int(
            (attempt.finished_at - attempt.started_at).total_seconds() * 1000
        )
        self.session.add(attempt)
        self.session.commit()

    def acquire_lease(
        self, run: CampaignWorkflowRun, *, owner: str, lease_seconds: int = 300
    ) -> bool:
        now = datetime.now(UTC)
        if run.lease_expires_at is not None and run.lease_expires_at > now:
            return run.lease_owner == owner
        run.lease_owner = owner
        run.lease_expires_at = now + timedelta(seconds=lease_seconds)
        run.status = WorkflowStatus.RUNNING
        self.session.add(run)
        self.session.commit()
        return True

    def release_lease(self, run: CampaignWorkflowRun) -> None:
        run.lease_owner = None
        run.lease_expires_at = None
        self.session.add(run)
        self.session.commit()
