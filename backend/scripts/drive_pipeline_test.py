"""Drive an end-to-end campaign pipeline test through the real job path.

Subcommands (run inside the backend container):

    uv run python -m scripts.drive_pipeline_test start --campaign-id <child> [...]
        Same service call as ``POST /campaign-internationalizations/{id}/start``:
        ensures country generations and inserts one durable outbox row per
        country. The scheduler/worker run every source Short of the country.

    uv run python -m scripts.drive_pipeline_test approve --campaign-id <child> [...]
        Records an operator approval (as the demo org member) for every run of
        those campaigns that is paused at a human gate, through
        ``CampaignWorkflowService.record_approval`` (the approvals API path),
        which enqueues the resume job in the outbox. The graph never approves.

    uv run python -m scripts.drive_pipeline_test status --campaign-id <child> [...]
        One line per run: country, Short, status, last node and gate state.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import uuid
from typing import Any

from sqlmodel import Session, col, select

from app.core.database import engine
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.resume import plan_resume
from app.modules.campaign_internationalization.service import (
    CampaignInternationalizationService,
)
from app.modules.campaign_workflow.schemas import (
    CampaignWorkflowApprovalCreate,
    WorkflowGate,
)
from app.modules.campaign_workflow.service import (
    CampaignWorkflowService,
    WorkflowGateStore,
)
from app.modules.organization.service import OrganizationService
from app.modules.users.models import User

DEFAULT_EMAIL = "demo.nibiru@example.com"
RATIONALE = "Operator test approval (end-to-end pipeline test)."
GATE_FOR_REASON: dict[str, WorkflowGate] = {
    "awaiting_strategy_approval": "strategy",
    "awaiting_final_review": "final_output",
}


def _member(session: Session, email: str) -> tuple[User, Any]:
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None:
        raise SystemExit(f"user not found: {email}")
    return user, OrganizationService(session).get_current_for_user(user)


def _runs(session: Session, campaign_ids: list[uuid.UUID]) -> list[CampaignWorkflowRun]:
    return list(
        session.exec(
            select(CampaignWorkflowRun)
            .where(col(CampaignWorkflowRun.campaign_id).in_(campaign_ids))
            .order_by(
                col(CampaignWorkflowRun.campaign_id),
                col(CampaignWorkflowRun.country_code),
                col(CampaignWorkflowRun.created_at),
            )
        ).all()
    )


async def start(campaign_ids: list[uuid.UUID], email: str) -> None:
    with Session(engine) as session:
        _, organization = _member(session, email)
        for campaign_id in campaign_ids:
            result = await CampaignInternationalizationService(
                session
            ).start_generation(campaign_id, organization)
            print(  # noqa: T201 - CLI output
                campaign_id,
                [(g.country_code, str(g.status)) for g in result.data],
            )


def approve(campaign_ids: list[uuid.UUID], email: str) -> None:
    with Session(engine) as session:
        user, organization = _member(session, email)
        store = WorkflowGateStore(session)
        service = CampaignWorkflowService(session)
        for run in _runs(session, campaign_ids):
            if run.status != "paused":
                continue
            gate = GATE_FOR_REASON.get(plan_resume(store, run).reason)
            if gate is None:
                continue
            artifact = store.current_gate_artifact(run.id, gate)
            if artifact is None:
                continue
            approval = service.record_approval(
                run.id,
                CampaignWorkflowApprovalCreate(
                    artifact_id=artifact.id,
                    artifact_hash=artifact.output_hash,
                    gate=gate,
                    decision="approved",
                    rationale=RATIONALE,
                ),
                organization,
                user,
            )
            print(  # noqa: T201 - CLI output
                f"approved {gate} run={run.id} {run.country_code} "
                f"artifact={artifact.node_id}:{artifact.id} approval={approval.id}"
            )


def status(campaign_ids: list[uuid.UUID]) -> None:
    with Session(engine) as session:
        store = WorkflowGateStore(session)
        rows = []
        for run in _runs(session, campaign_ids):
            last = session.exec(
                select(CampaignWorkflowAttempt)
                .where(col(CampaignWorkflowAttempt.run_id) == run.id)
                .order_by(col(CampaignWorkflowAttempt.started_at).desc())
            ).first()
            rows.append(
                {
                    "run": str(run.id),
                    "campaign": str(run.campaign_id)[:8],
                    "country": run.country_code,
                    "short": str((run.snapshot or {}).get("focus_short_id"))[:8],
                    "status": str(run.status),
                    "last": f"{last.node_id}:{last.status}" if last else None,
                    "gate": plan_resume(store, run).reason,
                }
            )
        print(json.dumps(rows, indent=1))  # noqa: T201 - CLI output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["start", "approve", "status"])
    parser.add_argument("--campaign-id", action="append", type=uuid.UUID, required=True)
    parser.add_argument("--email", default=DEFAULT_EMAIL)
    args = parser.parse_args()
    if args.command == "start":
        asyncio.run(start(args.campaign_id, args.email))
    elif args.command == "approve":
        approve(args.campaign_id, args.email)
    else:
        status(args.campaign_id)


if __name__ == "__main__":
    main()
