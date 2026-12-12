# ruff: noqa: T201
"""Run LangGraph node N01 (validate_and_snapshot) on its own.

Run from backend/ (inside the backend container):

    uv run python -m scripts.run_node_validate_and_snapshot --dry-run
    uv run python -m scripts.run_node_validate_and_snapshot --dry-run --fixture blocked
    uv run python -m scripts.run_node_validate_and_snapshot --live \
        --campaign-id <country-campaign-uuid> --generation-id <campaign_country_generation-uuid>

--dry-run  Runs the real node and the real snapshot evaluator against sanitized
           in-code fixtures (``ready``, ``blocked``, ``error``) with in-memory
           persistence. No database reads or writes.

--live     Builds the run input with the existing internationalization loader
           (``_load_generation_input``), creates or reuses the workflow run and
           runs N01 against PostgreSQL. NOTE: the loader has side effects of its
           own: it marks the country generation row RUNNING, clears its error
           message, commits, and ensures per-short generation rows exist. It
           returns nothing (and the script stops) when the generation is READY.
"""

import argparse
import asyncio
import json
import logging
import sys
import time
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.models import (
    AttemptStatus,
    CampaignWorkflowArtifact,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
    WorkflowStatus,
)
from app.infrastructure.workflows.campaign_generation.nodes.validate_and_snapshot import (
    NODE_ID,
    build_validate_and_snapshot_node,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    CountryShortInput,
)
from app.modules.campaign_internationalization.models import (
    CampaignCountryGenerationStatus,
)
from app.modules.campaign_workflow.snapshot_service import (
    AssetFacts,
    CampaignFacts,
    GenerationFacts,
    InputVersionFacts,
    PriceTierFacts,
    ProductFacts,
    ProfileFacts,
    SnapshotFacts,
    SnapshotResult,
    evaluate_snapshot,
)

FIXTURE_VERSION = "n01-fixture-v1"

# --------------------------------------------------------------------------- #
# Dry-run: in-memory persistence + sanitized fixtures
# --------------------------------------------------------------------------- #


class InMemoryPersistence:
    """Implements the N01 persistence port without a database."""

    def __init__(self, run: CampaignWorkflowRun) -> None:
        self.run = run
        self.attempts: list[CampaignWorkflowAttempt] = []
        self.artifacts: list[CampaignWorkflowArtifact] = []

    def get_run(self, run_id: uuid.UUID) -> CampaignWorkflowRun:
        if run_id != self.run.id:
            raise LookupError("workflow run not found")
        return self.run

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
            attempt=1 + sum(1 for item in self.attempts if item.node_id == node_id),
            status=AttemptStatus.RUNNING,
            input_hash=input_hash,
            input_artifact_ids=[str(value) for value in (input_artifact_ids or [])],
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
        del provider, model_version, prompt_id, prompt_hash, usage
        artifact = CampaignWorkflowArtifact(
            run_id=run.id,
            organization_id=run.organization_id,
            campaign_id=run.campaign_id,
            generation_id=run.generation_id,
            country_code=run.country_code,
            node_id=attempt.node_id,
            schema_version=schema_version,
            input_hash=attempt.input_hash,
            output_hash=canonical_hash(payload),
            payload=payload,
            asset_refs=assets or [],
            claims_refs=claims or [],
            evidence_refs=evidence or [],
            warnings=warnings or [],
        )
        self.artifacts.append(artifact)
        attempt.output_hash = artifact.output_hash
        attempt.output_artifact_ids = [str(artifact.id)]
        self._finish(attempt, AttemptStatus.SUCCEEDED)
        return artifact

    def fail_attempt(
        self, attempt: CampaignWorkflowAttempt, *, code: str, message: str
    ) -> None:
        attempt.error = {"code": code[:64], "message": message[:500]}
        self._finish(attempt, AttemptStatus.FAILED)

    @staticmethod
    def _finish(attempt: CampaignWorkflowAttempt, status: AttemptStatus) -> None:
        attempt.status = status
        attempt.finished_at = datetime.now(UTC)
        attempt.elapsed_ms = int(
            (attempt.finished_at - attempt.started_at).total_seconds() * 1000
        )


class FixtureSnapshotService:
    """Runs the real evaluator on fixture facts, or raises for the error case."""

    def __init__(self, facts: SnapshotFacts | None) -> None:
        self.facts = facts

    def snapshot(self, generation_input: CountryGenerationInput) -> SnapshotResult:
        if self.facts is None:
            raise RuntimeError("simulated loader failure (fixture 'error')")
        return evaluate_snapshot(generation_input, self.facts)


def _fixture_ids() -> dict[str, uuid.UUID]:
    names = [
        "org",
        "campaign",
        "source",
        "generation",
        "version",
        "product",
        "tier",
        "profile",
        "market",
        "short",
        "short_asset",
        "input_asset",
        "foreign_product",
    ]
    return {
        name: uuid.uuid5(uuid.NAMESPACE_URL, f"outreacher/n01/{name}") for name in names
    }


def _fixture_input(ids: dict[str, uuid.UUID]) -> CountryGenerationInput:
    return CountryGenerationInput(
        campaign_id=ids["campaign"],
        organization_id=ids["org"],
        organization_owner_id=uuid.uuid5(uuid.NAMESPACE_URL, "outreacher/n01/owner"),
        original_text="Sample launch ad copy for a fictional summer festival.",
        source_country_name="Romania",
        source_country_code="RO",
        source_language_name="Romanian",
        source_language_code="roma1327",
        objective="ticket_sales",
        product_context=["Festival pass: three-day general admission"],
        target_country_code="DE",
        target_country_name="Germany",
        target_language_code=None,
        shorts=[
            CountryShortInput(
                source_short_id=ids["short"],
                name="Teaser",
                date=datetime(2026, 6, 1, tzinfo=UTC),
                transcript=None,
                storage_key="fixture/short.mp4",
                generation_id=uuid.uuid5(uuid.NAMESPACE_URL, "outreacher/n01/shortgen"),
                status=CampaignCountryGenerationStatus.PENDING,
            )
        ],
        generation_id=ids["generation"],
    )


def _fixture_facts(name: str, ids: dict[str, uuid.UUID]) -> SnapshotFacts | None:
    if name == "error":
        return None
    product = ProductFacts(
        id=ids["product"],
        name="Festival pass",
        description="Three-day general admission.",
        price=Decimal("120.00"),
        event_start=date(2027, 7, 1),
        event_end=date(2027, 7, 3),
        venue="Fictional Park",
        price_tiers=(
            PriceTierFacts(
                id=ids["tier"],
                start_date=date(2027, 1, 1),
                end_date=date(2027, 3, 31),
                price=Decimal("99.00"),
            ),
        ),
    )
    ready = SnapshotFacts(
        campaign=CampaignFacts(ids["campaign"], ids["org"], ids["source"]),
        organization_found=True,
        organization_deletion_state="active",
        source_campaign=CampaignFacts(ids["source"], ids["org"], None),
        generation=GenerationFacts(ids["generation"], ids["campaign"], "DE"),
        target_country_selected=True,
        input_version=InputVersionFacts(
            id=ids["version"],
            campaign_id=ids["source"],
            version=2,
            original_text="Sample launch ad copy for a fictional summer festival.",
            objective="ticket_sales",
            source_country_code="RO",
            source_language_code="roma1327",
        ),
        products=(product,),
        profile=ProfileFacts(
            id=ids["profile"],
            description="Fictional events organizer.",
            positioning="Affordable summer festivals.",
            market_ids=(ids["market"],),
        ),
        assets=(
            AssetFacts(
                id=ids["short_asset"],
                role="source_short",
                owned=True,
                checksum="a" * 64,
                mime="video/mp4",
                processing_status="ready",
                short_id=ids["short"],
            ),
        ),
        source_short_ids=(ids["short"],),
    )
    if name == "ready":
        return ready
    # "blocked": edited input text, one foreign product, an unready input asset,
    # no profile. Every problem is reported; nothing is filled in.
    assert ready.input_version is not None
    return SnapshotFacts(
        campaign=ready.campaign,
        organization_found=True,
        organization_deletion_state="active",
        source_campaign=ready.source_campaign,
        generation=ready.generation,
        target_country_selected=True,
        input_version=InputVersionFacts(
            id=ids["version"],
            campaign_id=ids["source"],
            version=3,
            original_text="Edited after the run started.",
            objective="ticket_sales",
            source_country_code="RO",
            source_language_code="roma1327",
        ),
        products=(),
        foreign_product_ids=(ids["foreign_product"],),
        profile=None,
        assets=(
            *ready.assets,
            AssetFacts(
                id=ids["input_asset"],
                role="input_asset",
                owned=True,
                checksum="",
                mime="image/png",
                processing_status="processing",
            ),
        ),
        source_short_ids=ready.source_short_ids,
    )


def _fixture_run(generation_input: CountryGenerationInput) -> CampaignWorkflowRun:
    snapshot = generation_input.model_dump(mode="json")
    return CampaignWorkflowRun(
        organization_id=generation_input.organization_id,
        campaign_id=generation_input.campaign_id,
        generation_id=generation_input.generation_id,
        country_code=generation_input.target_country_code,
        input_hash=canonical_hash(snapshot),
        snapshot=snapshot,
        status=WorkflowStatus.RUNNING,
    )


async def _dry_run_one(name: str) -> bool:
    ids = _fixture_ids()
    generation_input = _fixture_input(ids)
    run = _fixture_run(generation_input)
    persistence = InMemoryPersistence(run)
    node = build_validate_and_snapshot_node(
        persistence=persistence,
        snapshot_service=FixtureSnapshotService(_fixture_facts(name, ids)),
    )
    state: CampaignGenerationState = {
        "workflow_run_id": run.id,
        "generation_input": generation_input,
    }
    started = time.perf_counter()
    update = await node(state)
    elapsed_ms = (time.perf_counter() - started) * 1000

    print(f"\n=== dry-run fixture={name} ({FIXTURE_VERSION}) ===")
    print(f"run_id: {run.id}")
    _print_attempts(persistence.attempts, elapsed_ms)
    artifact = persistence.artifacts[-1] if persistence.artifacts else None
    if artifact is not None:
        print(f"artifact_id: {artifact.id}  schema={artifact.schema_version}")
        print(f"asset_refs: {len(artifact.asset_refs)}")
        _print_findings(artifact.payload)
        print("payload:")
        print(json.dumps(artifact.payload, indent=2, sort_keys=True))
    print("state update:")
    print(json.dumps(update, indent=2, sort_keys=True, default=str))

    # Contract expectations per fixture.
    stage_error = update.get("stage_errors", {}).get(NODE_ID)
    if name == "ready":
        ok = artifact is not None and stage_error is None
    elif name == "blocked":
        ok = artifact is not None and stage_error == "SNAPSHOT_BLOCKED"
    else:
        ok = (
            artifact is None
            and stage_error == "SNAPSHOT_UNEXPECTED_ERROR"
            and persistence.attempts[-1].status == AttemptStatus.FAILED
        )
    print(f"contract check: {'PASS' if ok else 'FAIL'}")
    return ok


# --------------------------------------------------------------------------- #
# Live: PostgreSQL
# --------------------------------------------------------------------------- #


async def _live(campaign_id: uuid.UUID, generation_id: uuid.UUID) -> int:
    from sqlmodel import Session

    from app.core.database import engine
    from app.core.exceptions import AppError
    from app.infrastructure.tasks.campaign_internationalization import (
        _load_generation_input,
    )
    from app.infrastructure.workflows.campaign_generation.persistence import (
        WorkflowPersistence,
    )
    from app.modules.campaign_internationalization.models import (
        CampaignCountryGeneration,
    )
    from app.modules.campaign_workflow.snapshot_service import CampaignSnapshotService

    with Session(engine) as session:
        generation = session.get(CampaignCountryGeneration, generation_id)
        if generation is None or generation.campaign_id != campaign_id:
            print(
                "BLOCKED before N01: no campaign_country_generation row with this id "
                "for this campaign."
            )
            return 2
        try:
            generation_input = _load_generation_input(
                session, campaign_id, generation.country_code
            )
        except AppError as exc:
            print(f"BLOCKED before N01: loader error [{exc.code}] {exc.message}")
            return 2
        if generation_input is None:
            print(
                "BLOCKED before N01: loader returned no input (campaign is not a "
                "country version, organization inactive, target missing, or the "
                "generation is already READY)."
            )
            return 2

        persistence = WorkflowPersistence(session)
        run = persistence.create_or_get_run(generation_input)
        node = build_validate_and_snapshot_node(
            persistence=persistence,
            snapshot_service=CampaignSnapshotService(session),
        )
        started = time.perf_counter()
        update = await node(
            {"workflow_run_id": run.id, "generation_input": generation_input}
        )
        elapsed_ms = (time.perf_counter() - started) * 1000

        print(f"run_id: {run.id}")
        attempts = [
            item
            for item in persistence.list_attempts(run.id)
            if item.node_id == NODE_ID
        ]
        _print_attempts(attempts[-1:], elapsed_ms)
        artifact_id = update.get("workflow_artifact_ids", {}).get(NODE_ID)
        print(f"artifact_id: {artifact_id}")
        if artifact_id is not None:
            artifact = next(
                item
                for item in persistence.list_artifacts(run.id)
                if item.id == artifact_id
            )
            _print_findings(artifact.payload)
        print("state update:")
        print(json.dumps(update, indent=2, sort_keys=True, default=str))
        return 0 if NODE_ID not in update.get("stage_errors", {}) else 1


# --------------------------------------------------------------------------- #
# Output helpers
# --------------------------------------------------------------------------- #


def _print_attempts(attempts: list[CampaignWorkflowAttempt], elapsed_ms: float) -> None:
    for attempt in attempts:
        error = f" error={attempt.error}" if attempt.error else ""
        print(
            f"node {attempt.node_id} attempt={attempt.attempt} status={attempt.status} "
            f"service_version={attempt.service_version} "
            f"recorded_ms={attempt.elapsed_ms}{error}"
        )
    print(f"elapsed_ms (wall): {elapsed_ms:.1f}")


def _print_findings(payload: dict[str, Any]) -> None:
    print(f"snapshot status: {payload.get('status')}")
    for blocker in payload.get("blockers", []):
        print(f"  blocker {blocker['code']} [{blocker['field']}]: {blocker['message']}")
    for warning in payload.get("warnings", []):
        print(f"  warning {warning}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0] if __doc__ else None
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument(
        "--fixture",
        choices=["ready", "blocked", "error", "all"],
        default="all",
        help="dry-run fixture (default: all)",
    )
    parser.add_argument("--campaign-id", type=uuid.UUID)
    parser.add_argument("--generation-id", type=uuid.UUID)
    args = parser.parse_args()

    if args.live:
        if args.campaign_id is None or args.generation_id is None:
            parser.error("--live requires both --campaign-id and --generation-id")
        return asyncio.run(_live(args.campaign_id, args.generation_id))

    names = ["ready", "blocked", "error"] if args.fixture == "all" else [args.fixture]

    async def run_all() -> list[bool]:
        return [await _dry_run_one(name) for name in names]

    results = asyncio.run(run_all())
    print(f"\ndry-run contract checks: {sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sys.exit(main())
