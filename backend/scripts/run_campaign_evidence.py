# ruff: noqa: T201
"""Run the N05–N07 evidence slice with a stable fake or configured providers.

Run from backend/:
    uv run python -m scripts.run_campaign_evidence --dry-run --fixture sanitized-demo
    uv run python -m scripts.run_campaign_evidence --live --fixture sanitized-demo \
      --organization-id UUID --campaign-id UUID --generation-id UUID
"""

from __future__ import annotations

import argparse
import asyncio
import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from app.core.database import engine
from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowArtifact,
    CampaignWorkflowRun,
    WorkflowStatus,
)
from app.infrastructure.workflows.campaign_generation.nodes.evidence_contracts import (
    REQUIRED_RESEARCH_AREAS,
    CampaignEvidenceServices,
    EvidenceExecutionMetadata,
    KnowledgeAreaResult,
    KnowledgeCitation,
    KnowledgeRetrievalInput,
    KnowledgeRetrievalResult,
    MarketEvidenceResult,
    MarketResearchAreaResult,
    MarketResearchInput,
    ResearchAreaPlan,
    ResearchPlanInput,
    ResearchPlanResult,
)
from app.infrastructure.workflows.campaign_generation.nodes.evidence_services import (
    CampaignEvidenceServiceAdapter,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_research import (
    build_plan_research_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.research_market_evidence import (
    build_research_market_evidence_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.retrieve_org_knowledge import (
    build_retrieve_org_knowledge_node,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistence,
    WorkflowPersistencePort,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
)

FIXTURE_NAME = "sanitized-demo"


@dataclass
class _Attempt:
    id: UUID
    node_id: str
    input_hash: str
    started_at: float = 0.0
    error: dict[str, str] | None = None


@dataclass
class _BudgetEntry:
    id: UUID
    resource: str
    reserved: int
    node_id: str
    status: str = "reserved"
    consumed: int = 0


class _DryRunPersistence:
    def __init__(self) -> None:
        self.artifacts: list[CampaignWorkflowArtifact] = []
        self.attempts: list[_Attempt] = []
        self.budgets: dict[UUID, dict[str, int]] = {}
        self.entries: dict[UUID, _BudgetEntry] = {}

    def remaining_budget(self, run_id: UUID) -> dict[str, int]:
        limits = self.budgets.get(run_id, {})
        used: dict[str, int] = {}
        for entry in self.entries.values():
            if entry.status == "reserved":
                used[entry.resource] = used.get(entry.resource, 0) + entry.reserved
            elif entry.status == "settled":
                used[entry.resource] = used.get(entry.resource, 0) + entry.consumed
        return {key: max(0, limit - used.get(key, 0)) for key, limit in limits.items()}

    def reserve_budget(
        self, *, run_id: UUID, node_id: str, resource: str, amount: int
    ) -> _BudgetEntry:
        if amount <= 0 or self.remaining_budget(run_id).get(resource, 0) < amount:
            raise RuntimeError("dry-run workflow budget exhausted")
        entry = _BudgetEntry(
            id=uuid4(), resource=resource, reserved=amount, node_id=node_id
        )
        self.entries[entry.id] = entry
        return entry

    def settle_budget(self, *, entry_id: UUID, consumed: int) -> _BudgetEntry:
        entry = self.entries[entry_id]
        if consumed < 0 or consumed > entry.reserved:
            raise RuntimeError("invalid dry-run budget settlement")
        entry.consumed = consumed
        entry.status = "settled"
        return entry

    def begin_attempt(self, **kwargs: Any) -> _Attempt:
        attempt = _Attempt(
            id=uuid4(),
            node_id=kwargs["node_id"],
            input_hash=kwargs["input_hash"],
            started_at=time.monotonic(),
        )
        self.attempts.append(attempt)
        return attempt

    def save_artifact(self, **kwargs: Any) -> CampaignWorkflowArtifact:
        artifact = CampaignWorkflowArtifact(
            id=uuid4(),
            run_id=kwargs["run"].id,
            organization_id=kwargs["run"].organization_id,
            campaign_id=kwargs["run"].campaign_id,
            generation_id=kwargs["run"].generation_id,
            country_code=kwargs["run"].country_code,
            node_id=kwargs["attempt"].node_id,
            schema_version=kwargs["schema_version"],
            input_hash=kwargs["attempt"].input_hash,
            output_hash="0" * 64,
            payload=kwargs["payload"],
            evidence_refs=kwargs.get("evidence", []),
            warnings=kwargs.get("warnings", []),
        )
        self.artifacts.append(artifact)
        return artifact

    def fail_attempt(self, attempt: _Attempt, *, code: str, message: str) -> None:
        attempt.error = {"code": code, "message": message}


class _FakeEvidenceServices(CampaignEvidenceServices):
    async def retrieve_org_knowledge(
        self, request: KnowledgeRetrievalInput
    ) -> KnowledgeRetrievalResult:
        return KnowledgeRetrievalResult(
            organization_id=request.organization_id,
            index_revision=1,
            index_stale=False,
            stale_sources_excluded=0,
            areas=[
                KnowledgeAreaResult(
                    key=question.key,
                    citations=[
                        KnowledgeCitation(
                            passage_id=UUID("00000000-0000-4000-8000-000000000101"),
                            source_kind="organization_profile",
                            source_id="fixture-profile-v1",
                            source_title="Sanitized demo profile",
                            excerpt="Fixture only: approved brand voice is clear and direct.",
                            score=0.9,
                        )
                    ],
                )
                for question in request.questions
            ],
            metadata=EvidenceExecutionMetadata(
                service_version="fake-evidence-v1",
                provider="fake",
                model_version="fixture",
                queries=len(request.questions),
                model_calls=len(request.questions),
            ),
        )

    async def plan_research(
        self, request: ResearchPlanInput, prompt: Any
    ) -> ResearchPlanResult:
        return ResearchPlanResult(
            status="planned",
            required_areas=[
                ResearchAreaPlan(
                    area=area,
                    rationale="Fixture query for deterministic node contract review.",
                    query=f"sanitized demo {request.target_country_name} {area.replace('_', ' ')}",
                )
                for area in REQUIRED_RESEARCH_AREAS
            ],
            warnings=[],
            metadata=EvidenceExecutionMetadata(
                service_version="fake-evidence-v1",
                provider="fake",
                model_version="fixture",
                model_calls=1,
                input_tokens=100,
                output_tokens=100,
            ),
        )

    async def research_market_evidence(
        self, request: MarketResearchInput
    ) -> MarketEvidenceResult:
        return MarketEvidenceResult(
            areas=[
                MarketResearchAreaResult(
                    area=area,
                    status="unknown",
                    reason="Dry-run fake service performs no network search or fetch.",
                )
                for area in REQUIRED_RESEARCH_AREAS
            ],
            warnings=["Dry-run fake service; no external sources were accessed."],
            metadata=EvidenceExecutionMetadata(
                service_version="fake-evidence-v1",
                provider="fake",
                model_version="fixture",
            ),
        )


def _fixture_input() -> CountryGenerationInput:
    return CountryGenerationInput(
        campaign_id=UUID("00000000-0000-4000-8000-000000000201"),
        organization_id=UUID("00000000-0000-4000-8000-000000000202"),
        organization_owner_id=UUID("00000000-0000-4000-8000-000000000203"),
        original_text="A reusable bottle designed for everyday use.",
        source_country_name="United States",
        source_country_code="US",
        source_language_name="English",
        source_language_code="en",
        objective="awareness",
        product_context=["Reusable stainless steel bottle"],
        target_country_code="RO",
        target_country_name="Romania",
        target_language_code="ro",
        shorts=[],
        generation_id=UUID("00000000-0000-4000-8000-000000000204"),
    )


def _state(
    generation_input: CountryGenerationInput, run_id: UUID
) -> CampaignGenerationState:
    return {
        "generation_input": generation_input,
        "workflow_run_id": run_id,
        "workflow_artifact_ids": {},
        "node_outputs": {},
        "workflow_budget": {"queries": 12, "fetches": 20, "model_calls": 6},
    }


async def _run(args: argparse.Namespace) -> None:
    if args.fixture != FIXTURE_NAME:
        raise SystemExit(f"Unknown fixture: {args.fixture}")
    if args.dry_run:
        generation_input = _fixture_input()
        run = CampaignWorkflowRun(
            id=uuid4(),
            organization_id=generation_input.organization_id,
            campaign_id=generation_input.campaign_id,
            generation_id=generation_input.generation_id,
            country_code=generation_input.target_country_code,
            input_hash="0" * 64,
            snapshot=generation_input.model_dump(mode="json"),
            budget={
                "queries": 12,
                "fetches": 20,
                "model_calls": 6,
                "tokens": 50000,
            },
            status=WorkflowStatus.RUNNING,
        )
        fake_persistence = _DryRunPersistence()
        fake_persistence.budgets[run.id] = dict(run.budget)
        persistence: WorkflowPersistencePort = fake_persistence  # type: ignore[assignment]
        services: CampaignEvidenceServices = _FakeEvidenceServices()
        prompts = FileCampaignGenerationPromptService()
    else:
        if not (args.organization_id and args.campaign_id and args.generation_id):
            raise SystemExit(
                "Live mode requires --organization-id, --campaign-id, and --generation-id."
            )
        from sqlmodel import Session

        from app.infrastructure.tasks.campaign_internationalization import (
            _load_generation_input,
        )

        session = Session(engine)
        try:
            live_generation_input = _load_generation_input(
                session, UUID(args.campaign_id), args.target_country_code
            )
            if live_generation_input is None:
                raise SystemExit(
                    "No campaign generation input exists for that campaign and country."
                )
            if live_generation_input.organization_id != UUID(
                args.organization_id
            ) or live_generation_input.generation_id != UUID(args.generation_id):
                raise SystemExit(
                    "Selected organization or generation does not match the campaign snapshot."
                )
            concrete_persistence = WorkflowPersistence(session)
            run = concrete_persistence.create_or_get_run(live_generation_input)
            persistence = concrete_persistence
            services = CampaignEvidenceServiceAdapter(session)
            prompts = FileCampaignGenerationPromptService()
            await _execute(
                args.node,
                live_generation_input,
                run,
                persistence,
                services,
                prompts,
            )
        finally:
            session.close()
        return

    await _execute(args.node, generation_input, run, persistence, services, prompts)


async def _execute(
    selected_node: str,
    generation_input: CountryGenerationInput,
    run: CampaignWorkflowRun,
    persistence: WorkflowPersistencePort,
    services: CampaignEvidenceServices,
    prompts: Any,
) -> None:
    state = _state(generation_input, run.id)
    nodes = [
        ("N05", build_retrieve_org_knowledge_node(services, persistence, run)),
        (
            "N06",
            build_plan_research_node(services, persistence, run, prompts),
        ),
        (
            "N07",
            build_research_market_evidence_node(services, persistence, run),
        ),
    ]
    run_nodes = {"n05": 1, "n06": 2, "n07": 3, "slice": 3}[selected_node]
    if selected_node == "n05":
        run_nodes = 1
    started_total = time.monotonic()
    print(
        f"run_id={run.id} fixture={FIXTURE_NAME} mode={'dry-run' if isinstance(persistence, _DryRunPersistence) else 'live'}"
    )
    for node_id, node in nodes[:run_nodes]:
        started = time.monotonic()
        update = await node(state)
        state["workflow_artifact_ids"] = {
            **state.get("workflow_artifact_ids", {}),
            **update.get("workflow_artifact_ids", {}),
        }
        state["node_outputs"] = {
            **state.get("node_outputs", {}),
            **update.get("node_outputs", {}),
        }
        if "current_stage" in update:
            state["current_stage"] = update["current_stage"]
        output = state["node_outputs"][node_id]
        artifact_id = state["workflow_artifact_ids"][node_id]
        metadata = output.get("metadata", {})
        if node_id == "N05":
            preview = {
                "index_stale": output.get("index_stale"),
                "citation_count": sum(
                    len(area.get("citations", [])) for area in output.get("areas", [])
                ),
            }
        elif node_id == "N06":
            preview = {
                "status": output.get("status"),
                "planned_query_count": sum(
                    item.get("query") is not None
                    for item in output.get("required_areas", [])
                )
                + len(output.get("gap_followups", [])),
            }
        else:
            preview = {
                "source_count": len(output.get("sources", [])),
                "failure_count": len(output.get("access_failures", [])),
                "area_statuses": {
                    status: sum(
                        area.get("status") == status for area in output.get("areas", [])
                    )
                    for status in ("available", "unknown", "unavailable")
                },
            }
        print(
            f"{node_id}: status=complete elapsed_ms={int((time.monotonic() - started) * 1000)} "
            f"provider={metadata.get('provider')} model={metadata.get('model_version')} "
            f"usage={{tokens:{metadata.get('input_tokens', 0) + metadata.get('output_tokens', 0)}, "
            f"queries:{metadata.get('queries', 0)}, fetches:{metadata.get('fetches', 0)}, "
            f"model_calls:{metadata.get('model_calls', 0)}}} artifact_id={artifact_id}"
        )
        print(f"{node_id}: preview={preview}")
        if node_id == "N06":
            prompt = prompts.load("campaign_generation.plan_research", "1.1")
            print(
                f"{node_id}: prompt=campaign_generation.plan_research@1.1 hash={prompt.content_hash}"
            )
        if output.get("warnings"):
            print(f"{node_id}: warnings={str(output['warnings'])[:240]}")
    print(f"elapsed_total_ms={int((time.monotonic() - started_total) * 1000)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Use bounded fake services and in-memory persistence.",
    )
    mode.add_argument(
        "--live", action="store_true", help="Use the configured database and providers."
    )
    parser.add_argument("--fixture", required=True, choices=[FIXTURE_NAME])
    parser.add_argument(
        "--node", choices=["n05", "n06", "n07", "slice"], default="slice"
    )
    parser.add_argument("--organization-id")
    parser.add_argument("--campaign-id")
    parser.add_argument("--generation-id")
    parser.add_argument("--target-country-code", default="RO")
    asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    main()
