"""Hydrate graph state for an existing workflow run from persisted rows.

Graph state is not the audit history: on resume the state is rebuilt from the
newest artifact per node (``created_at desc, id desc`` -- the same ordering the
approval gates use, so a gate never sees its own artifact as stale) plus the
frozen ``run.snapshot``. ``stage_errors`` and counters always start empty.

Entry point (``resume_from``):

- ``"N25"`` when the current final-output artifact (N24 else N21) exists, the
  strategy is approved and the final output has a human decision;
- ``"N13"`` when the current strategy artifact (N12) has a human decision;
- ``None`` (not resumable) when no gate decision exists yet, or the latest
  decision is a rejection -- rejections leave the run PAUSED for a new decision.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
)
from app.modules.campaign_workflow.service import WorkflowGateStore

ResumeEntry = Literal["N13", "N25"]


@dataclass(frozen=True)
class ResumePlan:
    entry: ResumeEntry | None
    reason: str


# Nodes whose outputs are valid inputs when re-entering at the strategy gate.
# Anything later belongs to a previous pass and must be regenerated.
_PRE_STRATEGY_NODES = frozenset(f"N{index:02d}" for index in range(1, 13))


def hydrate_state(
    store: WorkflowGateStore,
    run: CampaignWorkflowRun,
    entry: ResumeEntry | None = None,
) -> CampaignGenerationState:
    """Fresh graph state for ``run`` built from its newest artifact per node."""
    latest = store.latest_artifacts_by_node(run.id)
    # Creator-analog artifacts (CA*) are run-level review data, never graph state.
    latest = {k: v for k, v in latest.items() if not k.startswith("CA")}
    if entry == "N13":
        latest = {
            node_id: artifact
            for node_id, artifact in latest.items()
            if node_id in _PRE_STRATEGY_NODES
        }
    node_outputs: dict[str, dict[str, Any]] = {
        node_id: dict(artifact.payload or {}) for node_id, artifact in latest.items()
    }
    return {
        "generation_input": CountryGenerationInput.model_validate(run.snapshot),
        "workflow_run_id": run.id,
        "workflow_artifact_ids": {
            node_id: artifact.id for node_id, artifact in latest.items()
        },
        "node_outputs": node_outputs,
        "stage_errors": {},
        "resume_from": entry,
        "revision_count": 1 if "N18" in latest else 0,
        "rerender_count": 0,
        "workflow_budget": dict(run.budget or {}),
    }


def plan_resume(store: WorkflowGateStore, run: CampaignWorkflowRun) -> ResumePlan:
    """Decide which gate a paused run re-enters, from persisted decisions only."""
    final = store.current_gate_artifact(run.id, "final_output")
    if final is not None:
        decision = store.latest_gate_decision(
            run_id=run.id, artifact=final, gate="final_output"
        )
        if decision is None:
            return ResumePlan(None, "awaiting_final_review")
        if decision.decision != "approved":
            return ResumePlan(None, "final_output_rejected")
        return ResumePlan("N25", "final_output_approved")
    strategy = store.current_gate_artifact(run.id, "strategy")
    if strategy is None:
        return ResumePlan(None, "no_gate_artifact")
    decision = store.latest_gate_decision(
        run_id=run.id, artifact=strategy, gate="strategy"
    )
    if decision is None:
        return ResumePlan(None, "awaiting_strategy_approval")
    if decision.decision != "approved":
        return ResumePlan(None, "strategy_rejected")
    return ResumePlan("N13", "strategy_approved")
