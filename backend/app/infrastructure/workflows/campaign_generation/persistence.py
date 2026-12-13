"""PostgreSQL persistence for versioned campaign workflow artifacts."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.core.config import settings
from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.models import (
    AttemptStatus,
    CampaignWorkflowApproval,
    CampaignWorkflowArtifact,
    CampaignWorkflowArtifactEvidence,
    CampaignWorkflowAttempt,
    CampaignWorkflowBudgetEntry,
    CampaignWorkflowRun,
    WorkflowStatus,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
)
from app.modules.campaign_internationalization.models import CampaignCountryGeneration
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

    def remaining_budget(self, run_id: uuid.UUID) -> dict[str, int]: ...

    def reserve_budget(
        self, *, run_id: uuid.UUID, node_id: str, resource: str, amount: int
    ) -> CampaignWorkflowBudgetEntry: ...

    def settle_budget(
        self, *, entry_id: uuid.UUID, consumed: int
    ) -> CampaignWorkflowBudgetEntry: ...

    def release_budget(self, entry_id: uuid.UUID) -> None: ...


class WorkflowPersistence:
    """Persists run snapshots, node attempts, and immutable validated outputs."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_or_get_run(
        self, generation_input: CountryGenerationInput
    ) -> CampaignWorkflowRun:
        generation = self.session.exec(
            select(CampaignCountryGeneration)
            .where(col(CampaignCountryGeneration.id) == generation_input.generation_id)
            .with_for_update()
        ).first()
        if generation is None or generation.campaign_id != generation_input.campaign_id:
            raise AppError(
                404, "campaign_generation_not_found", "Campaign generation not found."
            )
        snapshot = generation_input.model_dump(mode="json")
        input_hash = canonical_hash(snapshot)
        statement = select(CampaignWorkflowRun).where(
            col(CampaignWorkflowRun.generation_id) == generation_input.generation_id,
            col(CampaignWorkflowRun.input_hash) == input_hash,
        )
        configured_budget = {
            "queries": settings.CAMPAIGN_GENERATION_QUERY_BUDGET,
            "fetches": settings.CAMPAIGN_GENERATION_FETCH_BUDGET,
            "model_calls": settings.CAMPAIGN_GENERATION_MODEL_CALL_BUDGET,
            "tokens": settings.CAMPAIGN_GENERATION_TOKEN_BUDGET,
            "cost_micros": settings.CAMPAIGN_GENERATION_COST_BUDGET_MICROS,
        }
        run = self.session.exec(statement).first()
        if run is not None:
            if run.status == WorkflowStatus.FAILED:
                existing_budget = dict(run.budget or {})
                refreshed = {
                    key: (
                        max(existing_budget[key], value)
                        if isinstance(existing_budget.get(key), int)
                        and isinstance(value, int)
                        else value
                    )
                    for key, value in configured_budget.items()
                }
                if refreshed != existing_budget:
                    run.budget = refreshed
                    self.session.add(run)
                    self.session.commit()
                    self.session.refresh(run)
            return run
        run = CampaignWorkflowRun(
            organization_id=generation_input.organization_id,
            campaign_id=generation_input.campaign_id,
            generation_id=generation_input.generation_id,
            country_code=generation_input.target_country_code,
            input_hash=input_hash,
            snapshot=snapshot,
            budget=configured_budget,
            status=WorkflowStatus.RUNNING,
        )
        self.session.add(run)
        try:
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            existing = self.session.exec(statement).first()
            if existing is None:
                raise
            return existing
        self.session.refresh(run)
        return run

    def remaining_budget(self, run_id: uuid.UUID) -> dict[str, int]:
        run = self.get_run(run_id)
        entries = self.session.exec(
            select(CampaignWorkflowBudgetEntry).where(
                col(CampaignWorkflowBudgetEntry.run_id) == run.id
            )
        ).all()
        used: dict[str, int] = {}
        for entry in entries:
            if entry.status == "reserved":
                amount = entry.reserved
            elif entry.status == "settled":
                amount = entry.consumed
            else:
                amount = 0
            used[entry.resource] = used.get(entry.resource, 0) + amount
        return {
            resource: max(0, limit - used.get(resource, 0))
            for resource, limit in run.budget.items()
            if isinstance(limit, int)
        }

    def reserve_budget(
        self, *, run_id: uuid.UUID, node_id: str, resource: str, amount: int
    ) -> CampaignWorkflowBudgetEntry:
        if amount <= 0:
            raise AppError(
                422,
                "invalid_budget_reservation",
                "Budget reservation must be positive.",
            )
        run = self.session.exec(
            select(CampaignWorkflowRun)
            .where(col(CampaignWorkflowRun.id) == run_id)
            .with_for_update()
        ).first()
        if run is None:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        limit = run.budget.get(resource)
        if not isinstance(limit, int):
            raise AppError(
                422, "unknown_budget_resource", "Budget resource is not configured."
            )
        entries = self.session.exec(
            select(CampaignWorkflowBudgetEntry).where(
                col(CampaignWorkflowBudgetEntry.run_id) == run.id,
                col(CampaignWorkflowBudgetEntry.resource) == resource,
            )
        ).all()
        used = sum(
            entry.reserved if entry.status == "reserved" else entry.consumed
            for entry in entries
            if entry.status in {"reserved", "settled"}
        )
        if used + amount > limit:
            raise AppError(
                409, "campaign_budget_exhausted", "Campaign run budget is exhausted."
            )
        entry = CampaignWorkflowBudgetEntry(
            run_id=run.id,
            organization_id=run.organization_id,
            campaign_id=run.campaign_id,
            generation_id=run.generation_id,
            node_id=node_id,
            resource=resource,
            reserved=amount,
            consumed=0,
            status="reserved",
        )
        self.session.add(entry)
        self.session.commit()
        self.session.refresh(entry)
        return entry

    def release_budget(self, entry_id: uuid.UUID) -> None:
        entry = self.session.exec(
            select(CampaignWorkflowBudgetEntry)
            .where(col(CampaignWorkflowBudgetEntry.id) == entry_id)
            .with_for_update()
        ).first()
        if entry is None or entry.status != "reserved":
            return
        entry.status = "released"
        entry.settled_at = datetime.now(UTC)
        self.session.add(entry)
        self.session.commit()

    def settle_budget(
        self, *, entry_id: uuid.UUID, consumed: int
    ) -> CampaignWorkflowBudgetEntry:
        entry = self.session.exec(
            select(CampaignWorkflowBudgetEntry)
            .where(col(CampaignWorkflowBudgetEntry.id) == entry_id)
            .with_for_update()
        ).first()
        if entry is None:
            raise AppError(404, "budget_entry_not_found", "Budget entry not found.")
        if entry.status != "reserved" or consumed < 0 or consumed > entry.reserved:
            raise AppError(
                409, "invalid_budget_settlement", "Budget settlement is invalid."
            )
        entry.consumed = consumed
        entry.status = "settled"
        entry.settled_at = datetime.now(UTC)
        self.session.add(entry)
        self.session.commit()
        self.session.refresh(entry)
        return entry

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
        locked_run = self.session.exec(
            select(CampaignWorkflowRun)
            .where(col(CampaignWorkflowRun.id) == run.id)
            .with_for_update()
        ).first()
        if locked_run is None:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        run = locked_run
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
        locked_run = self.session.exec(
            select(CampaignWorkflowRun)
            .where(col(CampaignWorkflowRun.id) == run.id)
            .with_for_update()
        ).first()
        if locked_run is None:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        run = locked_run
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
        on_recorded: Callable[[CampaignWorkflowApproval], None] | None = None,
    ) -> CampaignWorkflowApproval:
        """Record an authorized human decision bound to the exact output hash.

        ``on_recorded`` may add rows (e.g. the resume outbox entry) to the same
        session so they commit atomically with the approval.
        """
        run = self.get_run(run_id)
        artifact = self.session.get(CampaignWorkflowArtifact, artifact_id)
        if artifact is None or artifact.run_id != run.id:
            raise AppError(
                404, "workflow_artifact_not_found", "Workflow artifact not found."
            )
        organization = self.session.get(Organization, run.organization_id)
        if organization is None or organization.user_id != user_id:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        if decision not in {"approved", "overridden", "rejected"}:
            raise AppError(
                422, "invalid_approval_decision", "Approval decision is invalid."
            )
        if gate not in {
            "strategy",
            "final_output",
            "cultural_guardrail",
            "calendar_guardrail",
        }:
            raise AppError(422, "invalid_approval_gate", "Approval gate is invalid.")
        expected_nodes = (
            {"N12"}
            if gate == "strategy"
            else {"N21", "N24"}
            if gate == "final_output"
            else {"localize_campaign_guardrails"}
        )
        if artifact.node_id not in expected_nodes:
            raise AppError(
                409,
                "approval_artifact_mismatch",
                "Artifact is not valid for this approval gate.",
            )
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
        # A decision does not change run status: the run stays PAUSED at its
        # gate until the resume job claims it (approval) or a later decision
        # supersedes a rejection. The resume job sets RUNNING via its lease.
        self.session.add(approval)
        if on_recorded is not None:
            on_recorded(approval)
        self.session.commit()
        self.session.refresh(approval)
        return approval

    def has_approval(
        self, *, run_id: uuid.UUID, artifact_id: uuid.UUID, gate: str
    ) -> bool:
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

    def set_run_status(
        self,
        run: CampaignWorkflowRun,
        status: WorkflowStatus,
        *,
        finished: bool = False,
    ) -> None:
        """Persist a run lifecycle status (graph integration owns this, not nodes)."""
        run.status = status
        run.finished_at = datetime.now(UTC) if finished else None
        self.session.add(run)
        self.session.commit()

    def latest_artifacts_by_node(
        self, run_id: uuid.UUID
    ) -> dict[str, CampaignWorkflowArtifact]:
        """Newest artifact per node id, ordered like the approval gate lookups."""
        rows = self.session.exec(
            select(CampaignWorkflowArtifact)
            .where(col(CampaignWorkflowArtifact.run_id) == run_id)
            .order_by(
                col(CampaignWorkflowArtifact.created_at).desc(),
                col(CampaignWorkflowArtifact.id).desc(),
            )
        ).all()
        latest: dict[str, CampaignWorkflowArtifact] = {}
        for row in rows:
            latest.setdefault(row.node_id, row)
        return latest

    def find_run_for_short(
        self, generation_id: uuid.UUID, focus_short_id: uuid.UUID | None
    ) -> CampaignWorkflowRun | None:
        """Newest run of a country generation for one source Short (or text-only)."""
        rows = self.session.exec(
            select(CampaignWorkflowRun)
            .where(col(CampaignWorkflowRun.generation_id) == generation_id)
            .order_by(
                col(CampaignWorkflowRun.created_at).desc(),
                col(CampaignWorkflowRun.id).desc(),
            )
        ).all()
        wanted = str(focus_short_id) if focus_short_id is not None else None
        for row in rows:
            if (row.snapshot or {}).get("focus_short_id") == wanted:
                return row
        return None
