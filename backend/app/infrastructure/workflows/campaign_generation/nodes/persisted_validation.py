"""Shared orchestration for persisted deterministic validation node results."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.models import CampaignWorkflowRun
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistencePort,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

MEDIA_VALIDATION_SERVICE_VERSION = "campaign-media-validation-v1"


async def execute_and_persist_validation[ResultT: BaseModel](
    *,
    state: CampaignGenerationState,
    persistence: WorkflowPersistencePort,
    run: CampaignWorkflowRun,
    node_id: str,
    result_type: type[ResultT],
    execute: Callable[[], Awaitable[ResultT]],
) -> dict[str, Any]:
    """Record an attempt before work and commit validated output before returning."""
    artifacts = state.get("workflow_artifact_ids", {})
    input_payload = {
        "generation_input": state.get("generation_input"),
        "node_outputs": state.get("node_outputs", {}),
        "artifact_ids": {key: str(value) for key, value in artifacts.items()},
    }
    serializable_input = {
        "generation_input": (
            input_payload["generation_input"].model_dump(mode="json")
            if input_payload["generation_input"] is not None
            else None
        ),
        "node_outputs": input_payload["node_outputs"],
        "artifact_ids": input_payload["artifact_ids"],
    }
    input_hash = canonical_hash(serializable_input)
    attempt = persistence.begin_attempt(
        run=run,
        node_id=node_id,
        input_hash=input_hash,
        input_artifact_ids=list(artifacts.values()),
        service_version=MEDIA_VALIDATION_SERVICE_VERSION,
    )
    try:
        generation_input = state.get("generation_input")
        if state.get("workflow_run_id") != run.id or generation_input is None:
            raise AppError(
                409,
                "workflow_run_mismatch",
                "Workflow run does not match the campaign state.",
            )
        if (
            generation_input.organization_id != run.organization_id
            or generation_input.campaign_id != run.campaign_id
            or generation_input.generation_id != run.generation_id
            or generation_input.target_country_code.upper()
            != run.country_code.upper()
        ):
            raise AppError(
                409,
                "workflow_scope_mismatch",
                "Campaign state scope does not match the workflow run.",
            )
        result = result_type.model_validate(await execute())
        payload = result.model_dump(mode="json")
        artifact = persistence.save_artifact(
            run=run,
            attempt=attempt,
            payload=payload,
            schema_version="1.0",
            warnings=list(getattr(result, "warnings", [])),
        )
    except Exception as exc:
        code = exc.code if isinstance(exc, AppError) else "node_execution_failed"
        message = (
            exc.message[:500]
            if isinstance(exc, AppError)
            else "Validation node failed; inspect safe service diagnostics."
        )
        persistence.fail_attempt(attempt, code=code, message=message)
        raise

    return {
        "node_outputs": {node_id: payload},
        "workflow_artifact_ids": {node_id: artifact.id},
        "current_stage": node_id,
    }
