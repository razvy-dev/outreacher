# ruff: noqa: T201
"""Evaluate the N16/N22 campaign media validation services.

Run from ``backend/``:
    uv run python -m scripts.evaluate_campaign_media_validation --dry-run
    uv run python -m scripts.evaluate_campaign_media_validation --live \
        --run-id <UUID> --organization-id <UUID>

Dry-run uses fake services and does not connect to PostgreSQL or object storage.
Live mode loads one explicit persisted run, its saved artifacts, and invokes the
real media validation services. It persists the N16/N22 results as run artifacts.
"""

from __future__ import annotations

import argparse
import asyncio
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlmodel import Session

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.models import (
    AttemptStatus,
    CampaignWorkflowArtifact,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
    WorkflowStatus,
)
from app.infrastructure.workflows.campaign_generation.nodes.preflight_render import (
    build_preflight_render_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.persisted_validation import (
    MEDIA_VALIDATION_SERVICE_VERSION,
)
from app.infrastructure.workflows.campaign_generation.nodes.validate_render_technically import (
    build_validate_render_technically_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.validation_contracts import (
    CampaignMediaValidationServices,
    RenderPreflightResult,
    TechnicalRenderQAResult,
    ValidationCheck,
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

SERVICE_ID = "CampaignMediaValidationService"
SERVICE_VERSION = MEDIA_VALIDATION_SERVICE_VERSION
SCHEMA_VERSION = "1.0"
DRY_RUN_FIXTURE_NAME = "sanitized-demo-us-to-ca"


class FakeCampaignMediaValidationServices:
    """Small deterministic outputs for a fast service-contract check."""

    async def preflight_render(
        self, state: CampaignGenerationState
    ) -> RenderPreflightResult:
        del state
        return RenderPreflightResult(
            status="ready",
            checks=[
                ValidationCheck(
                    key="fixture_contract",
                    status="passed",
                    message="Fake N16 service returned the supported result schema.",
                )
            ],
            selected_placement="dry-run-fixture",
        )

    async def validate_render_technically(
        self, state: CampaignGenerationState
    ) -> TechnicalRenderQAResult:
        del state
        return TechnicalRenderQAResult(
            status="unavailable",
            checks=[
                ValidationCheck(
                    key="fixture_contract",
                    status="unknown",
                    message="Fake N22 mode does not read media or object storage.",
                )
            ],
            warnings=["Dry-run does not decode a rendered MP4."],
        )


class FakeWorkflowPersistencePort:
    """In-memory persistence fake used by dry-run node factories."""

    def __init__(self) -> None:
        self.run = CampaignWorkflowRun(
            id=UUID("00000000-0000-4000-8000-000000000001"),
            organization_id=UUID("00000000-0000-4000-8000-000000000002"),
            campaign_id=UUID("00000000-0000-4000-8000-000000000003"),
            generation_id=UUID("00000000-0000-4000-8000-000000000004"),
            country_code="CA",
            input_hash="0" * 64,
            snapshot={},
            status=WorkflowStatus.RUNNING,
        )
        self._attempts: dict[str, int] = {}

    def get_run(self, run_id: UUID) -> CampaignWorkflowRun:
        if run_id != self.run.id:
            raise ValueError("unexpected fake run id")
        return self.run

    def begin_attempt(
        self,
        *,
        run: CampaignWorkflowRun,
        node_id: str,
        input_hash: str,
        input_artifact_ids: list[UUID] | None = None,
        service_version: str = "1",
    ) -> CampaignWorkflowAttempt:
        del input_artifact_ids, service_version
        attempt_number = self._attempts.get(node_id, 0) + 1
        self._attempts[node_id] = attempt_number
        return CampaignWorkflowAttempt(
            run_id=run.id,
            organization_id=run.organization_id,
            campaign_id=run.campaign_id,
            generation_id=run.generation_id,
            country_code=run.country_code,
            node_id=node_id,
            attempt=attempt_number,
            status=AttemptStatus.RUNNING,
            input_hash=input_hash,
            started_at=datetime.now(UTC),
        )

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
        del assets, claims, evidence, warnings
        del provider, model_version, prompt_id, prompt_hash, usage
        output_hash = canonical_hash(payload)
        artifact_id = uuid5(NAMESPACE_URL, f"dry-run:{attempt.node_id}:{output_hash}")
        return CampaignWorkflowArtifact(
            id=artifact_id,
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
        )

    def fail_attempt(
        self, attempt: CampaignWorkflowAttempt, *, code: str, message: str
    ) -> None:
        del attempt, code, message

    def has_approval(self, *, run_id: UUID, artifact_id: UUID, gate: str) -> bool:
        del run_id, artifact_id, gate
        return False


def _safe_error_code(exc: Exception) -> str:
    code = getattr(exc, "code", None)
    return code if isinstance(code, str) and code else "media_validation_failed"


def _result_findings(result: Any) -> list[str]:
    findings: list[str] = []
    findings.extend(getattr(result, "blockers", []))
    findings.extend(getattr(result, "critical_issues", []))
    findings.extend(getattr(result, "warnings", []))
    for check in getattr(result, "checks", []):
        if check.status in {"failed", "unknown", "warning"}:
            findings.append(f"{check.key}: {check.message}")
    return list(dict.fromkeys(findings))


def _print_result(
    *,
    node_id: str,
    result: Any,
    elapsed_ms: int,
    artifact_id: str,
    schema_version: str = SCHEMA_VERSION,
) -> None:
    print(
        f"{node_id} status={result.status} schema={schema_version} "
        f"service={SERVICE_ID} service_version={SERVICE_VERSION} "
        f"elapsed_ms={elapsed_ms} artifact_id={artifact_id}"
    )
    findings = _result_findings(result)
    if findings:
        for finding in findings[:20]:
            print(f"  QA: {finding[:500]}")
    else:
        print("  QA: no blockers or warnings")


def _merge_node_update(state: CampaignGenerationState, update: dict[str, Any]) -> None:
    for key in ("node_outputs", "workflow_artifact_ids", "stage_errors"):
        new_values = update.get(key)
        if new_values is not None:
            existing = state.get(key, {})
            state[key] = {**existing, **new_values}  # type: ignore[literal-required]
    for key, value in update.items():
        if key not in {"node_outputs", "workflow_artifact_ids", "stage_errors"}:
            state[key] = value  # type: ignore[literal-required]


def _print_live_result(
    *, node_id: str, state: CampaignGenerationState, elapsed_ms: int
) -> None:
    payload = state.get("node_outputs", {}).get(node_id)
    artifact_id = state.get("workflow_artifact_ids", {}).get(node_id)
    if payload is None:
        print(
            f"{node_id} status=error schema={SCHEMA_VERSION} "
            f"service={SERVICE_ID} service_version={SERVICE_VERSION} "
            f"elapsed_ms={elapsed_ms} "
            f"artifact_id={artifact_id or 'none'}"
        )
        print("  ERROR: Validation produced no persisted output.")
        return
    if node_id == "N16":
        result = RenderPreflightResult.model_validate(payload)
    else:
        result = TechnicalRenderQAResult.model_validate(payload)
    _print_result(
        node_id=node_id,
        result=result,
        elapsed_ms=elapsed_ms,
        artifact_id=str(artifact_id or "none"),
    )


async def run_dry() -> int:
    services: CampaignMediaValidationServices = FakeCampaignMediaValidationServices()
    fake_persistence = FakeWorkflowPersistencePort()
    persistence: WorkflowPersistencePort = fake_persistence
    fixture_input = CountryGenerationInput(
        organization_id=fake_persistence.run.organization_id,
        organization_owner_id=UUID("00000000-0000-4000-8000-000000000005"),
        campaign_id=fake_persistence.run.campaign_id,
        generation_id=fake_persistence.run.generation_id,
        original_text="A sanitized campaign fixture for node contract checks.",
        source_country_name="United States",
        source_country_code="US",
        source_language_name="English",
        source_language_code="en",
        objective="awareness",
        product_context=[],
        target_country_code="CA",
        target_country_name="Canada",
        shorts=[],
    )
    state = CampaignGenerationState(
        generation_input=fixture_input,
        workflow_run_id=fake_persistence.run.id,
        node_outputs={},
        workflow_artifact_ids={},
    )
    print(
        f"campaign_media_validation mode=dry-run fixture={DRY_RUN_FIXTURE_NAME} "
        f"organization_id={fake_persistence.run.organization_id} service={SERVICE_ID} "
        f"service_version={SERVICE_VERSION} schema={SCHEMA_VERSION}"
    )
    nodes = (
        ("N16", build_preflight_render_node(services, persistence)),
        ("N22", build_validate_render_technically_node(services, persistence)),
    )
    for node_id, node in nodes:
        started = time.perf_counter()
        try:
            update = await node(state)
            _merge_node_update(state, update)
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000)
            print(
                f"{node_id} status=error schema={SCHEMA_VERSION} "
                f"service={SERVICE_ID} service_version={SERVICE_VERSION} "
                f"elapsed_ms={elapsed_ms} artifact_id=unpersisted"
            )
            print(f"  ERROR [{_safe_error_code(exc)}]: Fake contract call failed.")
            return 1
        elapsed_ms = round((time.perf_counter() - started) * 1000)
        _print_live_result(node_id=node_id, state=state, elapsed_ms=elapsed_ms)
    print(f"run_id={fake_persistence.run.id} persistence=fake-no-db")
    return 0


def _state_from_run(
    run: CampaignWorkflowRun, artifacts: list[CampaignWorkflowArtifact]
) -> CampaignGenerationState:
    generation_input = CountryGenerationInput.model_validate(run.snapshot)
    state = CampaignGenerationState(
        generation_input=generation_input,
        workflow_run_id=run.id,
        workflow_budget=run.budget,
    )
    for artifact in artifacts:
        state.setdefault("node_outputs", {})[artifact.node_id] = artifact.payload
        state.setdefault("workflow_artifact_ids", {})[artifact.node_id] = artifact.id
    return state


async def run_live(run_id: UUID, organization_id: UUID) -> int:
    from app.core.database import engine
    from app.infrastructure.workflows.campaign_generation.media_validation import (
        CampaignMediaValidationService,
    )

    started_all = time.perf_counter()
    with Session(engine) as session:
        persistence = WorkflowPersistence(session)
        try:
            run = persistence.get_run(run_id)
        except AppError as exc:
            print(f"ERROR [{exc.code}]: Persisted workflow run was not found.")
            return 2
        if run.organization_id != organization_id:
            print(
                "ERROR [workflow_run_scope_mismatch]: Run is outside the selected organization."
            )
            return 2
        artifacts = persistence.list_artifacts(run.id)
        state = _state_from_run(run, artifacts)
        services: CampaignMediaValidationServices = CampaignMediaValidationService(
            session
        )
        nodes: tuple[
            tuple[str, Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]],
            ...,
        ] = (
            ("N16", build_preflight_render_node(services, persistence)),
            ("N22", build_validate_render_technically_node(services, persistence)),
        )
        print(
            f"campaign_media_validation mode=live run_id={run.id} "
            f"organization_id={run.organization_id} country={run.country_code} "
            f"service={SERVICE_ID} service_version={SERVICE_VERSION} "
            f"schema={SCHEMA_VERSION}"
        )
        print(
            "input_artifacts="
            + (
                ",".join(f"{a.node_id}:{a.id}" for a in artifacts)
                if artifacts
                else "none"
            )
        )
        failed = False
        for node_id, node in nodes:
            started = time.perf_counter()
            try:
                update = await node(state)
                _merge_node_update(state, update)
                elapsed_ms = round((time.perf_counter() - started) * 1000)
                _print_live_result(node_id=node_id, state=state, elapsed_ms=elapsed_ms)
                payload = state.get("node_outputs", {}).get(node_id, {})
                if payload.get("status") in {"failed", "blocked", "unavailable"}:
                    failed = True
            except Exception as exc:
                failed = True
                elapsed_ms = round((time.perf_counter() - started) * 1000)
                print(
                    f"{node_id} status=error schema={SCHEMA_VERSION} "
                    f"service={SERVICE_ID} service_version={SERVICE_VERSION} "
                    f"elapsed_ms={elapsed_ms} artifact_id=none"
                )
                if isinstance(exc, AppError):
                    print(f"  ERROR [{exc.code}]: {exc.message[:500]}")
                else:
                    print(
                        f"  ERROR [{_safe_error_code(exc)}]: "
                        "Validation node failed; inspect safe server diagnostics."
                    )
        elapsed_total_ms = round((time.perf_counter() - started_all) * 1000)
        print(
            f"run_id={run.id} artifacts_loaded={len(artifacts)} "
            f"elapsed_ms={elapsed_total_ms} status={'failed' if failed else 'complete'}"
        )
        return 1 if failed else 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--dry-run",
        action="store_true",
        help="Check typed service contracts with fakes.",
    )
    modes.add_argument(
        "--live", action="store_true", help="Read and validate a saved run."
    )
    parser.add_argument(
        "--run-id",
        type=UUID,
        help="Required persisted campaign workflow run UUID for --live.",
    )
    parser.add_argument(
        "--organization-id",
        type=UUID,
        help="Required organization UUID for --live; must match the selected run.",
    )
    args = parser.parse_args()
    if args.live and (args.run_id is None or args.organization_id is None):
        parser.error("--live requires explicit --run-id and --organization-id")
    if args.dry_run and (args.run_id is not None or args.organization_id is not None):
        parser.error("--run-id and --organization-id are only valid with --live")
    return args


if __name__ == "__main__":
    options = parse_args()
    raise SystemExit(
        asyncio.run(
            run_dry()
            if options.dry_run
            else run_live(options.run_id, options.organization_id)
        )
    )
