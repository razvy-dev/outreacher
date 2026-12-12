"""Small persistence and state helpers used by N05–N07 node factories."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import (
    EvidenceReference,
    canonical_hash,
)
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.nodes.evidence_contracts import (
    EvidenceExecutionMetadata,
    EvidenceNodeState,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistencePort,
)


def input_artifact_ids(state: EvidenceNodeState, names: tuple[str, ...]) -> list[UUID]:
    existing = state.get("workflow_artifact_ids", {})
    return [existing[name] for name in names if name in existing]


def remaining_budget(
    persistence: WorkflowPersistencePort,
    run: CampaignWorkflowRun,
    state: EvidenceNodeState,
    resource: str,
) -> int:
    state_budget = state.get("workflow_budget", {})
    available = persistence.remaining_budget(run.id)
    return max(0, available.get(resource, state_budget.get(resource, 0)))


def begin_node_attempt(
    *,
    persistence: WorkflowPersistencePort,
    run: CampaignWorkflowRun,
    node_id: str,
    request: BaseModel,
    upstream_ids: list[UUID],
    service_version: str,
):
    return persistence.begin_attempt(
        run=run,
        node_id=node_id,
        input_hash=canonical_hash(
            {
                "request": request.model_dump(mode="json"),
                "upstream_artifact_ids": [str(item) for item in upstream_ids],
            }
        ),
        input_artifact_ids=upstream_ids,
        service_version=service_version,
    )


def safe_fail(
    persistence: WorkflowPersistencePort,
    attempt: Any,
    exc: Exception,
    default_code: str,
) -> None:
    if isinstance(exc, AppError):
        code = exc.code
        message = exc.message
    else:
        code = getattr(exc, "code", default_code)
        message = "The workflow stage could not complete."
    persistence.fail_attempt(attempt, code=code, message=message)


def safe_error_code(exc: Exception, default_code: str) -> str:
    if isinstance(exc, AppError):
        return exc.code
    code = getattr(exc, "code", default_code)
    return code if isinstance(code, str) else default_code


def save_node_result(
    *,
    persistence: WorkflowPersistencePort,
    run: CampaignWorkflowRun,
    attempt: Any,
    result: BaseModel,
    metadata: EvidenceExecutionMetadata,
    evidence: list[EvidenceReference],
    warnings: list[str],
    prompt_id: str | None = None,
    prompt_hash: str | None = None,
) -> UUID:
    unique_evidence = {(item.kind, item.reference_id): item for item in evidence}
    artifact = persistence.save_artifact(
        run=run,
        attempt=attempt,
        payload=result.model_dump(mode="json"),
        schema_version="1.0",
        evidence=[item.model_dump(mode="json") for item in unique_evidence.values()],
        warnings=warnings,
        provider=metadata.provider,
        model_version=metadata.model_version,
        prompt_id=prompt_id,
        prompt_hash=prompt_hash,
        usage={
            "input_tokens": metadata.input_tokens,
            "output_tokens": metadata.output_tokens,
            "queries": metadata.queries,
            "fetches": metadata.fetches,
            "model_calls": metadata.model_calls,
        },
    )
    return artifact.id


def state_update(
    *,
    node_id: str,
    artifact_id: UUID,
    output: dict[str, Any],
) -> dict[str, Any]:
    return {
        "workflow_artifact_ids": {node_id: artifact_id},
        "node_outputs": {node_id: output},
        "current_stage": node_id,
    }


def validate_run_state(state: EvidenceNodeState, run: CampaignWorkflowRun) -> None:
    stated_run_id = state.get("workflow_run_id")
    if stated_run_id is not None and stated_run_id != run.id:
        raise AppError(
            409, "workflow_run_mismatch", "Workflow run does not match state."
        )
