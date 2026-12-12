"""Run the N13/N25 human-approval gate nodes for fast inspection.

Modes (run from ``backend/``, e.g. inside the backend container):

    uv run python scripts/run_node_approval_gates.py --dry-run
    uv run python scripts/run_node_approval_gates.py --live \
        --organization-id <uuid> --run-id <uuid>
    uv run python scripts/run_node_approval_gates.py --seed-fixture-n12 \
        --organization-id <uuid> --run-id <uuid>

``--dry-run`` uses in-memory fakes and shows the awaiting/approved/rejected
outcomes plus the missing-artifact error. ``--live`` runs both gate nodes
against a real run (they may write gate attempts/artifacts, never approvals).
``--seed-fixture-n12`` saves a clearly labelled fixture N12 strategy artifact
so the approval API can be exercised manually. This script never creates
approval records: decisions must come from an authenticated user through
``POST /campaign-workflow-runs/{run_id}/approvals``.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session

from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.models import (
    AttemptStatus,
    CampaignWorkflowApproval,
    CampaignWorkflowArtifact,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
    WorkflowStatus,
)
from app.infrastructure.workflows.campaign_generation.nodes.approval_gate import (
    ApprovalGatePort,
)
from app.infrastructure.workflows.campaign_generation.nodes.await_final_review import (
    build_await_final_review_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.await_strategy_approval import (
    build_await_strategy_approval_node,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

logger = logging.getLogger("run_node_approval_gates")

GATE_NODE_SOURCES = {"strategy": ("N12",), "final_output": ("N24", "N21")}


class FakeGateStore:
    """In-memory ApprovalGatePort for contract checks (no database)."""

    def __init__(self) -> None:
        self.run = CampaignWorkflowRun(
            organization_id=uuid.uuid4(),
            campaign_id=uuid.uuid4(),
            generation_id=uuid.uuid4(),
            country_code="RO",
            input_hash="0" * 64,
            snapshot={},
            status=WorkflowStatus.RUNNING,
        )
        self.artifacts: list[CampaignWorkflowArtifact] = []
        self.attempts: list[CampaignWorkflowAttempt] = []
        self.approvals: list[CampaignWorkflowApproval] = []

    # Fixture helpers (fake-only; the real store has no such methods).
    def add_artifact(
        self, node_id: str, payload: dict[str, Any]
    ) -> CampaignWorkflowArtifact:
        artifact = CampaignWorkflowArtifact(
            run_id=self.run.id,
            organization_id=self.run.organization_id,
            campaign_id=self.run.campaign_id,
            generation_id=self.run.generation_id,
            country_code=self.run.country_code,
            node_id=node_id,
            schema_version="fixture.v1",
            input_hash="1" * 64,
            output_hash=canonical_hash(payload),
            payload=payload,
        )
        self.artifacts.append(artifact)
        return artifact

    def add_decision(
        self, artifact: CampaignWorkflowArtifact, gate: str, decision: str
    ) -> None:
        self.approvals.append(
            CampaignWorkflowApproval(
                run_id=self.run.id,
                artifact_id=artifact.id,
                organization_id=self.run.organization_id,
                campaign_id=self.run.campaign_id,
                generation_id=self.run.generation_id,
                country_code=self.run.country_code,
                artifact_hash=artifact.output_hash,
                gate=gate,
                decision=decision,
                decided_by_user_id=uuid.uuid4(),
                rationale="fake reviewer" if decision == "rejected" else None,
            )
        )

    # ApprovalGatePort
    def get_run(self, run_id: uuid.UUID) -> CampaignWorkflowRun:
        assert run_id == self.run.id
        return self.run

    def get_run_artifact(
        self, run_id: uuid.UUID, artifact_id: uuid.UUID
    ) -> CampaignWorkflowArtifact | None:
        return next(
            (a for a in self.artifacts if a.id == artifact_id and a.run_id == run_id),
            None,
        )

    def current_gate_artifact(
        self, run_id: uuid.UUID, gate: str
    ) -> CampaignWorkflowArtifact | None:
        for node_id in GATE_NODE_SOURCES.get(gate, ()):
            matches = [a for a in self.artifacts if a.node_id == node_id]
            if matches:
                return matches[-1]
        return None

    def latest_gate_decision(
        self, *, run_id: uuid.UUID, artifact: CampaignWorkflowArtifact, gate: str
    ) -> CampaignWorkflowApproval | None:
        matches = [
            a
            for a in self.approvals
            if a.artifact_id == artifact.id
            and a.gate == gate
            and a.artifact_hash == artifact.output_hash
        ]
        return matches[-1] if matches else None

    def begin_attempt(
        self,
        *,
        run: CampaignWorkflowRun,
        node_id: str,
        input_hash: str,
        input_artifact_ids: list[uuid.UUID] | None = None,
        service_version: str = "1",
    ) -> CampaignWorkflowAttempt:
        attempt = CampaignWorkflowAttempt(
            run_id=run.id,
            organization_id=run.organization_id,
            campaign_id=run.campaign_id,
            generation_id=run.generation_id,
            country_code=run.country_code,
            node_id=node_id,
            attempt=1 + sum(1 for a in self.attempts if a.node_id == node_id),
            status=AttemptStatus.RUNNING,
            input_hash=input_hash,
            input_artifact_ids=[str(v) for v in input_artifact_ids or []],
            service_version=service_version,
        )
        self.attempts.append(attempt)
        return attempt

    def save_artifact(
        self,
        *,
        run: CampaignWorkflowRun,
        attempt: CampaignWorkflowAttempt,
        payload: dict[str, Any],
        schema_version: str,
        **_: Any,
    ) -> CampaignWorkflowArtifact:
        artifact = self.add_artifact(attempt.node_id, payload)
        artifact.schema_version = schema_version
        attempt.status = AttemptStatus.SUCCEEDED
        attempt.output_artifact_ids = [str(artifact.id)]
        return artifact

    def fail_attempt(
        self, attempt: CampaignWorkflowAttempt, *, code: str, message: str
    ) -> None:
        attempt.status = AttemptStatus.FAILED
        attempt.error = {"code": code, "message": message}


def _run_gate(
    node_id: str, store: ApprovalGatePort, state: CampaignGenerationState
) -> dict[str, Any]:
    builder = (
        build_await_strategy_approval_node
        if node_id == "N13"
        else build_await_final_review_node
    )
    return asyncio.run(builder(store)(state))


def _describe(
    label: str, result: dict[str, Any], attempts: list[CampaignWorkflowAttempt]
) -> None:
    logger.info("%-34s -> %s", label, _compact(result))
    for attempt in attempts:
        logger.info(
            "    attempt %s#%d status=%s error=%s outputs=%s",
            attempt.node_id,
            attempt.attempt,
            attempt.status,
            attempt.error,
            attempt.output_artifact_ids,
        )


def _compact(result: dict[str, Any]) -> dict[str, Any]:
    return {
        key: (
            {k: str(v) for k, v in value.items()} if isinstance(value, dict) else value
        )
        for key, value in result.items()
    }


def dry_run() -> int:
    logger.info("DRY RUN (in-memory fakes, no database, no approvals created by nodes)")
    scenarios: list[tuple[str, str, str | None]] = [
        ("N13 no decision", "N13", None),
        ("N13 approved", "N13", "approved"),
        ("N13 rejected", "N13", "rejected"),
        ("N25 approved (N24 preferred)", "N25", "approved"),
        ("N25 rejected", "N25", "rejected"),
    ]
    for label, node_id, decision in scenarios:
        store = FakeGateStore()
        gate = "strategy" if node_id == "N13" else "final_output"
        ids: dict[str, uuid.UUID] = {}
        if node_id == "N13":
            target = store.add_artifact("N12", {"strategy": "fixture"})
            ids["N12"] = target.id
        else:
            ids["N21"] = store.add_artifact("N21", {"render": "v1"}).id
            target = store.add_artifact("N24", {"render": "v2-fixed"})
            ids["N24"] = target.id
        if decision is not None:
            store.add_decision(target, gate, decision)
        state: CampaignGenerationState = {
            "workflow_run_id": store.run.id,
            "workflow_artifact_ids": ids,
        }
        result = _run_gate(node_id, store, state)
        _describe(label, result, store.attempts)
        gate_artifacts = [a for a in store.artifacts if a.node_id == node_id]
        for artifact in gate_artifacts:
            logger.info(
                "    %s artifact %s payload=%s",
                artifact.schema_version,
                artifact.id,
                artifact.payload,
            )

    store = FakeGateStore()
    missing = _run_gate(
        "N13", store, {"workflow_run_id": store.run.id, "workflow_artifact_ids": {}}
    )
    _describe("N13 missing N12 artifact", missing, store.attempts)

    store = FakeGateStore()
    old = store.add_artifact("N12", {"strategy": "v1"})
    store.add_decision(old, "strategy", "approved")
    store.add_artifact("N12", {"strategy": "v2"})
    stale = _run_gate(
        "N13",
        store,
        {"workflow_run_id": store.run.id, "workflow_artifact_ids": {"N12": old.id}},
    )
    _describe("N13 state points at old N12", stale, store.attempts)
    return 0


def _require_owned_run(
    session: Session, run_id: uuid.UUID, organization_id: uuid.UUID
) -> CampaignWorkflowRun:
    run = session.get(CampaignWorkflowRun, run_id)
    if run is None or run.organization_id != organization_id:
        logger.error("Run %s not found in organization %s", run_id, organization_id)
        raise SystemExit(2)
    return run


def _register_models() -> None:
    """Import every module router so all SQLModel tables (FK targets) are mapped."""
    import app.api.router  # noqa: F401


def live(run_id: uuid.UUID, organization_id: uuid.UUID) -> int:
    _register_models()
    from app.core.database import engine
    from app.modules.campaign_workflow.service import WorkflowGateStore

    with Session(engine) as session:
        run = _require_owned_run(session, run_id, organization_id)
        store = WorkflowGateStore(session)
        ids: dict[str, uuid.UUID] = {}
        for artifact in store.list_artifacts(run.id):
            ids[artifact.node_id] = artifact.id  # ordered by created_at: latest wins
        for gate in GATE_NODE_SOURCES:
            current = store.current_gate_artifact(run.id, gate)
            if current is not None:
                ids[current.node_id] = current.id
        logger.info(
            "LIVE run=%s status=%s country=%s", run.id, run.status, run.country_code
        )
        logger.info(
            "    gated artifact ids: %s",
            {k: str(v) for k, v in ids.items() if k in {"N12", "N21", "N24"}},
        )
        for node_id in ("N13", "N25"):
            before = {a.id for a in store.list_attempts(run.id)}
            result = _run_gate(
                node_id,
                store,
                {"workflow_run_id": run.id, "workflow_artifact_ids": dict(ids)},
            )
            new_attempts = [
                a for a in store.list_attempts(run.id) if a.id not in before
            ]
            _describe(f"{node_id}", result, new_attempts)
    return 0


def seed_fixture_n12(run_id: uuid.UUID, organization_id: uuid.UUID) -> int:
    _register_models()
    from app.core.database import engine
    from app.infrastructure.workflows.campaign_generation.persistence import (
        WorkflowPersistence,
    )

    with Session(engine) as session:
        run = _require_owned_run(session, run_id, organization_id)
        persistence = WorkflowPersistence(session)
        seeded_at = datetime.now(UTC).isoformat()
        input_hash = canonical_hash(
            {"fixture": True, "run_id": str(run.id), "seeded_at": seeded_at}
        )
        attempt = persistence.begin_attempt(
            run=run, node_id="N12", input_hash=input_hash, service_version="fixture-n12"
        )
        artifact = persistence.save_artifact(
            run=run,
            attempt=attempt,
            payload={
                "fixture": True,
                "label": "FIXTURE N12 strategy for approval-gate verification; not AI output",
                "seeded_at": seeded_at,
                "strategy": {
                    "angle": "fixture angle",
                    "offer": "fixture offer",
                    "unknowns": ["fixture: no real evidence"],
                },
            },
            schema_version="fixture.n12.v0",
            provider="fixture",
            warnings=["fixture artifact: not produced by N12"],
        )
        logger.info(
            "Seeded fixture N12 artifact id=%s output_hash=%s (no approval created)",
            artifact.id,
            artifact.output_hash,
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--seed-fixture-n12", action="store_true")
    parser.add_argument("--run-id", type=uuid.UUID)
    parser.add_argument("--organization-id", type=uuid.UUID)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    if args.dry_run:
        return dry_run()
    if args.run_id is None or args.organization_id is None:
        parser.error(
            "--live and --seed-fixture-n12 require --run-id and --organization-id"
        )
    if args.live:
        return live(args.run_id, args.organization_id)
    return seed_fixture_n12(args.run_id, args.organization_id)


if __name__ == "__main__":
    sys.exit(main())
