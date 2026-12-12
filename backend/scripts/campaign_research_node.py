"""Run one campaign research node against a sanitized fixture and saved run."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlmodel import Session

from app.core.database import engine
from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowArtifact,
)
from app.infrastructure.workflows.campaign_generation.nodes.assess_competitors_and_conventions import (
    build_assess_competitors_and_conventions_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.assess_consumer_and_offer_fit import (
    build_assess_consumer_and_offer_fit_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.map_audience_and_interests import (
    build_map_audience_and_interests_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.synthesize_strategy import (
    build_synthesize_strategy_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.verify_placement_constraints import (
    build_verify_placement_constraints_node,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistence,
)
from app.infrastructure.workflows.campaign_generation.research_service_adapter import (
    CampaignResearchServiceAdapter,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
)
from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "campaign-research-smoke-v1.json"
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)
NODE_BUILDERS = {
    "N08": build_map_audience_and_interests_node,
    "N09": build_assess_competitors_and_conventions_node,
    "N10": build_assess_consumer_and_offer_fit_node,
    "N11": build_verify_placement_constraints_node,
    "N12": build_synthesize_strategy_node,
}


@dataclass(frozen=True)
class NodeServices:
    research: CampaignResearchServiceAdapter
    prompts: FileCampaignGenerationPromptService
    persistence: WorkflowPersistence


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--dry-run", action="store_true", help="Use bounded fake outcomes."
    )
    mode.add_argument(
        "--live",
        action="store_true",
        help="Call the configured provider where evidence permits.",
    )
    parser.add_argument("--node", required=True, choices=tuple(NODE_BUILDERS))
    parser.add_argument(
        "--fixture",
        required=True,
        choices=("campaign-research-smoke",),
        help="Explicit sanitized, version-controlled input fixture.",
    )
    parser.add_argument("--organization-id", required=True, type=UUID)
    parser.add_argument("--owner-user-id", required=True, type=UUID)
    parser.add_argument("--run-id", required=True, type=UUID)
    return parser.parse_args()


def _load_fixture(name: str) -> dict[str, Any]:
    value = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Fixture root must be a JSON object.")
    if value.get("fixture_id") != name:
        raise ValueError("Fixture name does not match the selected fixture file.")
    return value


def _validate_selected_run(
    *,
    persistence: WorkflowPersistence,
    organization_id: UUID,
    owner_user_id: UUID,
    run_id: UUID,
    fixture: dict[str, Any],
) -> tuple[Any, CountryGenerationInput]:
    run = persistence.get_run(run_id)
    if run.organization_id != organization_id:
        raise ValueError(
            "Selected workflow run does not belong to the requested organization."
        )
    organization = persistence.session.get(Organization, organization_id)
    if (
        organization is None
        or organization.user_id != owner_user_id
        or organization.deletion_state != DeletionState.ACTIVE
    ):
        raise ValueError("Selected organization is unavailable to the specified owner.")
    generation_input = CountryGenerationInput.model_validate(run.snapshot)
    if generation_input.organization_id != organization_id:
        raise ValueError(
            "Run snapshot organization does not match the selected organization."
        )
    fixture_fields = fixture.get("snapshot_fields")
    if not isinstance(fixture_fields, dict):
        raise ValueError("Fixture snapshot fields are invalid.")
    snapshot = generation_input.model_dump(mode="json")
    mismatches = [
        field
        for field, expected in fixture_fields.items()
        if snapshot.get(field) != expected
    ]
    if mismatches:
        raise ValueError(
            "Selected run does not match the sanitized fixture fields: "
            + ", ".join(sorted(mismatches))
        )
    if run.cancel_requested:
        raise ValueError("Selected workflow run has been cancelled.")
    return run, generation_input


def _result_preview(output: dict[str, Any]) -> dict[str, Any]:
    """Print shape/status only; never dump source excerpts or organization text."""
    preview: dict[str, Any] = {"status": output.get("status")}
    for key in (
        "motivation_analogues",
        "interest_mappings",
        "examples",
        "observed_conventions",
        "offer_decisions",
        "constraints",
        "evidence_ids",
        "warnings",
        "unknowns",
        "limitations",
        "contradictions",
        "unresolved_claims",
    ):
        value = output.get(key)
        if isinstance(value, list):
            preview[f"{key}_count"] = len(value)
    return preview


async def _run(args: argparse.Namespace) -> int:
    fixture = _load_fixture(args.fixture)
    with Session(engine) as session:
        persistence = WorkflowPersistence(session)
        run, generation_input = _validate_selected_run(
            persistence=persistence,
            organization_id=args.organization_id,
            owner_user_id=args.owner_user_id,
            run_id=args.run_id,
            fixture=fixture,
        )
        lease_owner = f"research-smoke:{uuid4()}"
        if not persistence.acquire_lease(run, owner=lease_owner, lease_seconds=180):
            raise ValueError("Another worker holds the selected workflow run lease.")
        try:
            artifacts: list[CampaignWorkflowArtifact] = persistence.list_artifacts(
                run.id
            )
            state: CampaignGenerationState = {
                "workflow_run_id": run.id,
                "generation_input": generation_input,
                "workflow_artifact_ids": {},
                "node_outputs": {},
            }
            for artifact in artifacts:
                state["workflow_artifact_ids"][artifact.node_id] = artifact.id
                state["node_outputs"][artifact.node_id] = artifact.payload

            research = CampaignResearchServiceAdapter(
                session=session,
                persistence=persistence,
                dry_run=args.dry_run,
            )
            services = NodeServices(
                research=research,
                prompts=FileCampaignGenerationPromptService(),
                persistence=persistence,
            )
            node = NODE_BUILDERS[args.node](services)
            started = time.monotonic()
            result = await node(state)
            elapsed_ms = int((time.monotonic() - started) * 1000)
            output = result["node_outputs"][args.node]
            artifact_id = result["workflow_artifact_ids"][args.node]
            attempt = next(
                item
                for item in reversed(persistence.list_attempts(run.id))
                if item.node_id == args.node
            )
            logger.info(
                "%s",
                json.dumps(
                    {
                        "run_id": str(run.id),
                        "node": args.node,
                        "status": output.get("status", "succeeded"),
                        "elapsed_ms": elapsed_ms,
                        "provider": attempt.provider,
                        "model_version": attempt.model_version,
                        "service_version": attempt.service_version,
                        "prompt_id": attempt.prompt_id,
                        "prompt_hash": attempt.prompt_hash,
                        "usage": attempt.usage,
                        "artifact_id": str(artifact_id),
                        "output_preview": _result_preview(output),
                        "qa_findings": output.get("warnings", [])
                        + output.get("unknowns", [])
                        + output.get("limitations", []),
                        "mode": "dry-run" if args.dry_run else "live",
                    },
                    ensure_ascii=False,
                ),
            )
            return 0
        finally:
            persistence.release_lease(run)


def main() -> int:
    args = _arguments()
    try:
        return asyncio.run(_run(args))
    except Exception as exc:
        code = getattr(exc, "code", "campaign_research_smoke_failed")
        message = getattr(exc, "message", None)
        if not isinstance(message, str):
            message = (
                str(exc)
                if isinstance(exc, ValueError)
                else "Selected node could not complete."
            )
        logger.error(
            "%s",
            json.dumps(
                {
                    "node": args.node,
                    "status": "failed",
                    "error": {"code": str(code)[:64], "message": message[:500]},
                    "mode": "dry-run" if args.dry_run else "live",
                },
                ensure_ascii=False,
            ),
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
