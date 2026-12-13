"""Persistence for creator-analog artifacts on the existing workflow tables."""

import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, func, select

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.models import (
    AttemptStatus,
    CampaignWorkflowApproval,
    CampaignWorkflowArtifact,
    CampaignWorkflowArtifactEvidence,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistence,
)
from app.modules.creator_analogs.constants import (
    JOB_STALE_SECONDS,
    ROLE_GATE,
    SERVICE_VERSION,
)

EvidenceRef = dict[str, Any]


def aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def source_record_ref(
    source_record_id: uuid.UUID, content_hash: str | None
) -> EvidenceRef:
    return {
        "kind": "source_record",
        "reference_id": str(source_record_id),
        "content_hash": content_hash,
    }


def dedupe_refs(refs: Sequence[EvidenceRef] | None) -> list[EvidenceRef]:
    """One entry per reference id: the evidence table's key would collide otherwise."""
    unique: dict[str, EvidenceRef] = {}
    for ref in refs or []:
        unique.setdefault(str(ref.get("reference_id", "")), ref)
    return [ref for key, ref in unique.items() if key]


def new_input_hash(node_id: str, action: str, previous: uuid.UUID | None) -> str:
    """Unique per job start so ``save_artifact`` never returns an older identical row."""
    return canonical_hash(
        {
            "node": node_id,
            "action": action,
            "previous": str(previous) if previous else None,
            "nonce": uuid.uuid4().hex,
        }
    )


class CreatorAnalogsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.persistence = WorkflowPersistence(session)

    # ------------------------------------------------------------------ reads

    def get_owned_run(
        self, run_id: uuid.UUID, organization_id: uuid.UUID
    ) -> CampaignWorkflowRun:
        run = self.session.get(CampaignWorkflowRun, run_id)
        if run is None or run.organization_id != organization_id:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        return run

    def latest(
        self, run_id: uuid.UUID, node_id: str
    ) -> CampaignWorkflowArtifact | None:
        return self.session.exec(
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

    def latest_attempt(
        self, run_id: uuid.UUID, node_id: str
    ) -> CampaignWorkflowAttempt | None:
        return self.session.exec(
            select(CampaignWorkflowAttempt)
            .where(
                col(CampaignWorkflowAttempt.run_id) == run_id,
                col(CampaignWorkflowAttempt.node_id) == node_id,
            )
            .order_by(
                col(CampaignWorkflowAttempt.started_at).desc(),
                col(CampaignWorkflowAttempt.attempt).desc(),
            )
        ).first()

    def count_attempts(self, run_id: uuid.UUID, node_id: str) -> int:
        return int(
            self.session.exec(
                select(func.count())
                .select_from(CampaignWorkflowAttempt)
                .where(
                    col(CampaignWorkflowAttempt.run_id) == run_id,
                    col(CampaignWorkflowAttempt.node_id) == node_id,
                )
            ).one()
        )

    def get_attempt(self, attempt_id: uuid.UUID) -> CampaignWorkflowAttempt | None:
        return self.session.get(CampaignWorkflowAttempt, attempt_id)

    def role_approval(
        self, run_id: uuid.UUID, artifact: CampaignWorkflowArtifact
    ) -> CampaignWorkflowApproval | None:
        return self.session.exec(
            select(CampaignWorkflowApproval)
            .where(
                col(CampaignWorkflowApproval.run_id) == run_id,
                col(CampaignWorkflowApproval.gate) == ROLE_GATE,
                col(CampaignWorkflowApproval.artifact_id) == artifact.id,
                col(CampaignWorkflowApproval.artifact_hash) == artifact.output_hash,
                col(CampaignWorkflowApproval.decision).in_(["approved", "overridden"]),
            )
            .order_by(col(CampaignWorkflowApproval.created_at).desc())
        ).first()

    # ------------------------------------------------------------------- jobs

    def claim_job(
        self,
        run: CampaignWorkflowRun,
        node_id: str,
        input_hash: str,
        input_artifact_ids: list[uuid.UUID],
        max_attempts: int,
        limit_code: str,
    ) -> CampaignWorkflowAttempt:
        """Reject double starts and over-limit reruns, then open a RUNNING attempt."""
        locked = self.session.exec(
            select(CampaignWorkflowRun)
            .where(col(CampaignWorkflowRun.id) == run.id)
            .with_for_update()
        ).first()
        if locked is None:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        latest = self.latest_attempt(locked.id, node_id)
        if latest is not None and latest.status == AttemptStatus.RUNNING:
            age = (datetime.now(UTC) - aware(latest.started_at)).total_seconds()
            if age < JOB_STALE_SECONDS:
                raise AppError(
                    409, "creator_analogs_job_running", "This step is already running."
                )
            self.persistence.fail_attempt(
                latest, code="job_timeout", message="The job did not finish in time."
            )
            locked = (
                self.session.exec(
                    select(CampaignWorkflowRun)
                    .where(col(CampaignWorkflowRun.id) == run.id)
                    .with_for_update()
                ).first()
                or locked
            )
        if self.count_attempts(locked.id, node_id) >= max_attempts:
            raise AppError(
                429, limit_code, "The limit for this step on this run was reached."
            )
        return self.persistence.begin_attempt(
            run=locked,
            node_id=node_id,
            input_hash=input_hash,
            input_artifact_ids=input_artifact_ids,
            service_version=SERVICE_VERSION,
        )

    def save_job_artifact(
        self,
        attempt_id: uuid.UUID,
        payload: dict[str, Any],
        schema_version: str,
        evidence_refs: Sequence[EvidenceRef],
        warnings: list[str],
        *,
        provider: str | None,
        model_version: str | None,
        prompt_id: str | None,
        prompt_hash: str | None,
        usage: dict[str, Any],
    ) -> CampaignWorkflowArtifact:
        attempt = self.session.get(CampaignWorkflowAttempt, attempt_id)
        if attempt is None:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        run = self.persistence.get_run(attempt.run_id)
        return self.persistence.save_artifact(
            run=run,
            attempt=attempt,
            payload=payload,
            schema_version=schema_version,
            evidence=dedupe_refs(evidence_refs),
            warnings=warnings,
            provider=provider,
            model_version=model_version,
            prompt_id=prompt_id,
            prompt_hash=prompt_hash,
            usage=usage,
        )

    def fail_job(self, attempt_id: uuid.UUID, code: str, message: str) -> None:
        attempt = self.session.get(CampaignWorkflowAttempt, attempt_id)
        if attempt is not None and attempt.status == AttemptStatus.RUNNING:
            self.persistence.fail_attempt(attempt, code=code, message=message)

    # ------------------------------------------------------- human revisions

    def append_revision(
        self,
        run: CampaignWorkflowRun,
        node_id: str,
        schema_version: str,
        expected_artifact_id: uuid.UUID | None,
        build: Callable[[CampaignWorkflowArtifact | None], dict[str, Any]],
        action: str,
        evidence_refs: Sequence[EvidenceRef] | None = None,
        approval: tuple[uuid.UUID, str, str | None] | None = None,
    ) -> CampaignWorkflowArtifact:
        """Append an immutable revision under a run lock; optimistic-concurrency checked."""
        locked = self.session.exec(
            select(CampaignWorkflowRun)
            .where(col(CampaignWorkflowRun.id) == run.id)
            .with_for_update()
        ).first()
        if locked is None:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        latest = self.latest(locked.id, node_id)
        if (latest.id if latest else None) != expected_artifact_id:
            raise AppError(
                409,
                "creator_analogs_stale",
                "This data changed since you loaded it. Reload and try again.",
            )
        payload = build(latest)
        refs = dedupe_refs(evidence_refs)
        artifact = CampaignWorkflowArtifact(
            run_id=locked.id,
            organization_id=locked.organization_id,
            campaign_id=locked.campaign_id,
            generation_id=locked.generation_id,
            country_code=locked.country_code,
            node_id=node_id,
            schema_version=schema_version,
            input_hash=canonical_hash(
                {
                    "node": node_id,
                    "action": action,
                    "previous": str(latest.id) if latest else None,
                }
            ),
            output_hash=canonical_hash(payload),
            payload=payload,
            evidence_refs=refs,
        )
        self.session.add(artifact)
        self.session.flush()
        for ref in refs:
            self.session.add(
                CampaignWorkflowArtifactEvidence(
                    artifact_id=artifact.id,
                    organization_id=locked.organization_id,
                    reference_kind=str(ref.get("kind", "unknown"))[:32],
                    reference_id=str(ref["reference_id"])[:128],
                    content_hash=ref.get("content_hash"),
                )
            )
        if approval is not None:
            user_id, decision, note = approval
            self.session.add(
                CampaignWorkflowApproval(
                    run_id=locked.id,
                    artifact_id=artifact.id,
                    organization_id=locked.organization_id,
                    campaign_id=locked.campaign_id,
                    generation_id=locked.generation_id,
                    country_code=locked.country_code,
                    artifact_hash=artifact.output_hash,
                    gate=ROLE_GATE,
                    decision=decision,
                    decided_by_user_id=user_id,
                    rationale=note[:2000] if note else None,
                )
            )
        self.session.commit()
        self.session.refresh(artifact)
        return artifact
