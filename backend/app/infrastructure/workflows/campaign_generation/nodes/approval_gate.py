"""Shared read-only human-approval gate step used by N13 and N25.

Gate nodes only READ human decisions. They never create approval records and
never change run status; pause/resume is owned by workflow integration.
"""

import uuid
from dataclasses import dataclass
from typing import Any, Protocol

from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowApproval,
    CampaignWorkflowArtifact,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

GATE_RUN_MISSING = "GATE_RUN_MISSING"
GATE_ARTIFACT_MISSING = "GATE_ARTIFACT_MISSING"
GATE_ARTIFACT_STALE = "GATE_ARTIFACT_STALE"
SERVICE_VERSION = "approval-gate-1"


class ApprovalGatePort(Protocol):
    """Persistence reads/writes a gate node needs. No approval mutation on purpose."""

    def get_run(self, run_id: uuid.UUID) -> CampaignWorkflowRun: ...

    def get_run_artifact(
        self, run_id: uuid.UUID, artifact_id: uuid.UUID
    ) -> CampaignWorkflowArtifact | None: ...

    def current_gate_artifact(
        self, run_id: uuid.UUID, gate: str
    ) -> CampaignWorkflowArtifact | None: ...

    def latest_gate_decision(
        self, *, run_id: uuid.UUID, artifact: CampaignWorkflowArtifact, gate: str
    ) -> CampaignWorkflowApproval | None: ...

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


@dataclass(frozen=True)
class GateSpec:
    node_id: str
    gate: str
    source_nodes: tuple[str, ...]
    schema_version: str
    awaiting_stage: str
    rejected_code: str


def _error(spec: GateSpec, state: CampaignGenerationState, code: str) -> dict[str, Any]:
    return {
        "current_stage": spec.node_id,
        "stage_errors": {**state.get("stage_errors", {}), spec.node_id: code},
    }


def run_approval_gate(
    spec: GateSpec, store: ApprovalGatePort, state: CampaignGenerationState
) -> dict[str, Any]:
    run_id = state.get("workflow_run_id")
    if run_id is None:
        return _error(spec, state, GATE_RUN_MISSING)
    artifact_ids = state.get("workflow_artifact_ids", {})
    artifact_id = next(
        (artifact_ids[node] for node in spec.source_nodes if node in artifact_ids),
        None,
    )
    if artifact_id is None:
        return _error(spec, state, GATE_ARTIFACT_MISSING)

    run = store.get_run(run_id)
    artifact = store.get_run_artifact(run.id, artifact_id)
    if artifact is None:
        return _error(spec, state, GATE_ARTIFACT_MISSING)
    current = store.current_gate_artifact(run.id, spec.gate)
    if current is not None and current.id != artifact.id:
        return _error(spec, state, GATE_ARTIFACT_STALE)

    decision = store.latest_gate_decision(
        run_id=run.id, artifact=artifact, gate=spec.gate
    )
    if decision is None:
        return {"current_stage": spec.awaiting_stage}

    input_hash = canonical_hash(
        {
            "gate": spec.gate,
            "artifact_id": str(artifact.id),
            "artifact_hash": artifact.output_hash,
            "approval_id": str(decision.id),
        }
    )
    attempt = store.begin_attempt(
        run=run,
        node_id=spec.node_id,
        input_hash=input_hash,
        input_artifact_ids=[artifact.id],
        service_version=SERVICE_VERSION,
    )
    if decision.decision != "approved":
        store.fail_attempt(
            attempt,
            code=spec.rejected_code,
            message=f"Human reviewer rejected artifact {artifact.id} ({artifact.node_id}).",
        )
        return _error(spec, state, spec.rejected_code)

    gate_payload = {
        "gate": spec.gate,
        "artifact_id": str(artifact.id),
        "artifact_hash": artifact.output_hash,
        "approval_id": str(decision.id),
        "decision": decision.decision,
        "decided_at": decision.created_at.isoformat(),
    }
    gate_artifact = store.save_artifact(
        run=run,
        attempt=attempt,
        payload=gate_payload,
        schema_version=spec.schema_version,
    )
    return {
        "current_stage": spec.node_id,
        "workflow_artifact_ids": {**artifact_ids, spec.node_id: gate_artifact.id},
        # Downstream nodes read the human decision from state, never the DB.
        "node_outputs": {spec.node_id: gate_payload},
    }
