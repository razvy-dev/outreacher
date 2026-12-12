"""N01 validate_and_snapshot: thin orchestration around the snapshot service.

Reads the run id and generation input from state, records a node attempt,
asks the domain snapshot service to validate and freeze input references,
persists the validated result as an immutable artifact and returns only this
node's compact state keys. A ``blocked`` snapshot is still a validated output:
it is persisted and reported through ``stage_errors``.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowArtifact,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
)
from app.modules.campaign_workflow.snapshot_service import (
    SNAPSHOT_SERVICE_VERSION,
    SnapshotResult,
)

logger = logging.getLogger(__name__)

NODE_ID = "N01"
ERROR_BLOCKED = "SNAPSHOT_BLOCKED"
ERROR_STATE_INVALID = "SNAPSHOT_STATE_INVALID"
ERROR_RUN_MISMATCH = "SNAPSHOT_RUN_MISMATCH"
ERROR_UNEXPECTED = "SNAPSHOT_UNEXPECTED_ERROR"


class SnapshotPersistencePort(Protocol):
    """Subset of ``WorkflowPersistencePort`` used by N01."""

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


class SnapshotServicePort(Protocol):
    """Domain capability: validate inputs and freeze references for a run."""

    def snapshot(self, generation_input: CountryGenerationInput) -> SnapshotResult: ...


def _error_update(code: str) -> dict[str, Any]:
    return {"current_stage": NODE_ID, "stage_errors": {NODE_ID: code}}


def _summary(
    result: SnapshotResult, artifact: CampaignWorkflowArtifact
) -> dict[str, Any]:
    return {
        "status": result.status,
        "schema_version": result.schema_version,
        "output_hash": artifact.output_hash,
        "blocker_codes": sorted({blocker.code for blocker in result.blockers}),
        "warning_count": len(result.warnings),
        "input_version": result.input_version.version if result.input_version else None,
        "product_count": len(result.products),
        "asset_count": len(result.assets),
    }


def build_validate_and_snapshot_node(
    *,
    persistence: SnapshotPersistencePort,
    snapshot_service: SnapshotServicePort,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def validate_and_snapshot(state: CampaignGenerationState) -> dict[str, Any]:
        run_id = state.get("workflow_run_id")
        generation_input = state.get("generation_input")
        if run_id is None or generation_input is None:
            return _error_update(ERROR_STATE_INVALID)

        attempt: CampaignWorkflowAttempt | None = None
        try:
            run = persistence.get_run(run_id)
            attempt = persistence.begin_attempt(
                run=run,
                node_id=NODE_ID,
                input_hash=canonical_hash(run.snapshot),
                service_version=SNAPSHOT_SERVICE_VERSION,
            )
            if (
                run.organization_id != generation_input.organization_id
                or run.campaign_id != generation_input.campaign_id
                or run.generation_id != generation_input.generation_id
            ):
                persistence.fail_attempt(
                    attempt,
                    code=ERROR_RUN_MISMATCH,
                    message="Workflow run scope does not match the generation input.",
                )
                return _error_update(ERROR_RUN_MISMATCH)

            result = snapshot_service.snapshot(generation_input)
            artifact = persistence.save_artifact(
                run=run,
                attempt=attempt,
                payload=result.model_dump(mode="json"),
                schema_version=result.schema_version,
                assets=[
                    ref.model_dump(mode="json") for ref in result.asset_references()
                ],
                warnings=list(result.warnings),
            )
        except Exception as exc:
            # Log the exception type only: messages may carry SQL params or input text.
            logger.error(
                "N01 validate_and_snapshot failed for run %s: %s",
                run_id,
                type(exc).__name__,
            )
            if attempt is not None:
                try:
                    persistence.fail_attempt(
                        attempt,
                        code=ERROR_UNEXPECTED,
                        message="Input validation and snapshot could not be completed.",
                    )
                except Exception as record_exc:
                    logger.error(
                        "N01 could not record failed attempt for run %s: %s",
                        run_id,
                        type(record_exc).__name__,
                    )
            return _error_update(ERROR_UNEXPECTED)

        update: dict[str, Any] = {
            "workflow_artifact_ids": {NODE_ID: artifact.id},
            "node_outputs": {NODE_ID: _summary(result, artifact)},
            "current_stage": NODE_ID,
        }
        if result.status == "blocked":
            update["stage_errors"] = {NODE_ID: ERROR_BLOCKED}
        return update

    return validate_and_snapshot
