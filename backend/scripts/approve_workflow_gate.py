"""Record a human gate decision on a campaign workflow run, as an org member.

Same code path as ``POST /campaign-workflow-runs/{run_id}/approvals``
(``CampaignWorkflowService.record_approval``): the decision is bound to the
current gate artifact's exact hash and, when approved, a resume row is added
to the durable outbox so the scheduler re-enqueues the run. The graph never
approves on its own; this script exists so operators can drive end-to-end
tests from a shell.

Usage (inside the backend container):
    uv run python -m scripts.approve_workflow_gate --run-id <uuid> --gate strategy
    uv run python -m scripts.approve_workflow_gate --run-id <uuid> --gate final_output \
        --decision rejected --rationale "Caption overlaps the logo."
"""

from __future__ import annotations

import argparse
import json
import uuid

from sqlmodel import Session, select

from app.core.database import engine
from app.modules.campaign_workflow.schemas import CampaignWorkflowApprovalCreate
from app.modules.campaign_workflow.service import (
    CampaignWorkflowService,
    WorkflowGateStore,
)
from app.modules.organization.service import OrganizationService
from app.modules.users.models import User

DEFAULT_EMAIL = "demo.nibiru@example.com"
DEFAULT_RATIONALE = "Operator test approval (end-to-end pipeline test)."


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True, type=uuid.UUID)
    parser.add_argument("--gate", required=True, choices=["strategy", "final_output"])
    parser.add_argument(
        "--decision", default="approved", choices=["approved", "rejected"]
    )
    parser.add_argument("--rationale", default=DEFAULT_RATIONALE)
    parser.add_argument("--email", default=DEFAULT_EMAIL)
    args = parser.parse_args()

    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == args.email)).first()
        if user is None:
            raise SystemExit(f"user not found: {args.email}")
        organization = OrganizationService(session).get_current_for_user(user)
        store = WorkflowGateStore(session)
        artifact = store.current_gate_artifact(args.run_id, args.gate)
        if artifact is None:
            raise SystemExit(f"no artifact under review for gate {args.gate}")
        approval = CampaignWorkflowService(session).record_approval(
            args.run_id,
            CampaignWorkflowApprovalCreate(
                artifact_id=artifact.id,
                artifact_hash=artifact.output_hash,
                gate=args.gate,
                decision=args.decision,
                rationale=args.rationale,
            ),
            organization,
            user,
        )
        print(  # noqa: T201 - CLI output
            json.dumps(
                {
                    "approval_id": str(approval.id),
                    "gate": args.gate,
                    "decision": args.decision,
                    "artifact_id": str(artifact.id),
                    "artifact_node": artifact.node_id,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
