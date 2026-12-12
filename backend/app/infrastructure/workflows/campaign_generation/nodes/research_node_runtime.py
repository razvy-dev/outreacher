"""Shared orchestration helpers for persisted campaign research nodes."""

from __future__ import annotations

import hashlib
from typing import Any, Protocol

from pydantic import BaseModel

from app.infrastructure.ai.prompts.document import (
    CampaignGenerationPromptService,
    PromptDocument,
)
from app.infrastructure.workflows.campaign_generation.artifacts import (
    canonical_hash,
)
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowArtifact,
)
from app.infrastructure.workflows.campaign_generation.nodes.research_contracts import (
    CampaignNodeExecution,
    CampaignNodeUsage,
    CampaignResearchServices,
    CompetitorConventionResult,
    ConsumerOfferResult,
    PlacementRulesResult,
    ResearchNodeInput,
    StrategyResult,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistencePort,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)


class PersistedResearchNodeServices(Protocol):
    @property
    def research(self) -> CampaignResearchServices: ...

    @property
    def prompts(self) -> CampaignGenerationPromptService: ...

    @property
    def persistence(self) -> WorkflowPersistencePort: ...


def _failure_code(exc: Exception) -> str:
    code = getattr(exc, "code", None)
    return code[:64] if isinstance(code, str) and code else "campaign_node_failed"


def _failure_message(exc: Exception) -> str:
    """Persist only deliberately safe error text, never arbitrary provider detail."""
    message = getattr(exc, "message", None)
    if isinstance(message, str) and message.strip():
        return message[:500]
    return f"Campaign node failed ({type(exc).__name__})."


def _evidence_references(
    node_input: ResearchNodeInput,
    result: BaseModel,
    execution: CampaignNodeExecution,
) -> list[dict[str, Any]]:
    known = {item.evidence_id: item for item in node_input.evidence}
    additional = {item.reference_id: item for item in execution.evidence_refs}
    payload = result.model_dump(mode="json")
    identifiers = set(_collect_evidence_ids(payload))
    references: list[dict[str, Any]] = []
    for evidence_id in sorted(identifiers):
        item = known.get(evidence_id)
        if item is not None:
            kind = item.kind
            content_hash = item.content_hash
        elif evidence_id in additional:
            kind = additional[evidence_id].kind
            content_hash = additional[evidence_id].content_hash
        else:
            # N11 resolves current placement rules in its service call; these
            # references are returned with the validated constraint itself.
            kind = "placement_rule"
            content_hash = None
        references.append(
            {
                "kind": kind,
                "reference_id": evidence_id,
                "content_hash": content_hash,
            }
        )
    return references


def _collect_evidence_ids(value: Any) -> list[str]:
    identifiers: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "evidence_ids" and isinstance(child, list):
                identifiers.extend(item for item in child if isinstance(item, str))
            elif key == "evidence_id" and isinstance(child, str):
                identifiers.append(child)
            else:
                identifiers.extend(_collect_evidence_ids(child))
    elif isinstance(value, list):
        for child in value:
            identifiers.extend(_collect_evidence_ids(child))
    return identifiers


def _validate_citations(
    node_input: ResearchNodeInput,
    result: BaseModel,
    execution: CampaignNodeExecution,
) -> None:
    known_ids = {item.evidence_id for item in node_input.evidence}
    known_ids.update(item.reference_id for item in execution.evidence_refs)
    result_ids = set(_collect_evidence_ids(result.model_dump(mode="python")))
    unknown_ids = result_ids - known_ids
    if unknown_ids:
        # Placement-rule IDs are produced by N11's verifier, not supplied in
        # the initial source-evidence set. All other citations must resolve.
        if result.__class__.__name__ == "PlacementRulesResult":
            known_ids.update(
                getattr(item, "evidence_id", "")
                for item in getattr(result, "constraints", [])
            )
            unknown_ids = result_ids - known_ids
        if unknown_ids:
            raise ValueError("Node output referenced evidence absent from its input.")


def _validate_result_invariants(result: BaseModel) -> None:
    if isinstance(result, CompetitorConventionResult):
        if result.status == "available" and len(result.examples) < 2:
            raise ValueError(
                "Competitor assessment must report insufficient evidence below two examples."
            )
    elif isinstance(result, ConsumerOfferResult):
        for decision in result.offer_decisions:
            if decision.recommendation == "adapt" and (
                not decision.proposed_value or not decision.evidence_ids
            ):
                raise ValueError(
                    "Offer adaptations require a proposed value and supporting evidence."
                )
    elif isinstance(result, PlacementRulesResult):
        if result.status == "verified" and (
            not result.platform
            or not result.placement
            or not result.checked_at
            or not result.rule_set_version
            or result.aspect_ratio is None
            or result.min_duration_ms is None
            or result.max_duration_ms is None
            or not result.constraints
            or not any(item.safe_zone is not None for item in result.constraints)
        ):
            raise ValueError(
                "Verified placement rules require source-backed constraints."
            )
    elif isinstance(result, StrategyResult):
        if result.status == "ready" and (
            result.contradictions or result.unresolved_claims
        ):
            raise ValueError(
                "Strategy with unresolved contradictions or claims cannot be marked ready."
            )
        if result.status == "ready" and not result.evidence_ids:
            raise ValueError("Ready strategy requires evidence references.")


def _node_result(
    *,
    node_id: str,
    result: BaseModel,
    artifact: CampaignWorkflowArtifact,
) -> dict[str, Any]:
    """Return reducer-backed partial maps for safe parallel fan-out joins."""
    return {
        "node_outputs": {node_id: result.model_dump(mode="json")},
        "workflow_artifact_ids": {node_id: artifact.id},
    }


async def execute_research_node[ResultModel: BaseModel](
    state: CampaignGenerationState,
    *,
    services: PersistedResearchNodeServices,
    node_id: str,
    schema_version: str,
    result_type: type[ResultModel],
    prepare_input: Any,
    execute: Any,
    prompt_id: str | None = None,
    prompt_version: str | None = None,
) -> dict[str, Any]:
    """Run a bounded service capability and persist its validated artifact."""
    run_id = state.get("workflow_run_id")
    if run_id is None:
        raise ValueError("Workflow run ID is required for a persisted node.")
    run = services.persistence.get_run(run_id)
    attempt = None
    prompt: PromptDocument | None = None
    execution: CampaignNodeExecution | None = None
    service_version = "1"
    fallback_hash = canonical_hash(
        {
            "run_input_hash": run.input_hash,
            "node_id": node_id,
            "upstream_artifact_ids": sorted(
                str(item)
                for item in (state.get("workflow_artifact_ids") or {}).values()
            ),
        }
    )
    try:
        node_input = await prepare_input(state)
        if node_input.organization_id != run.organization_id:
            raise ValueError("Node input organization does not match workflow run.")
        if node_input.campaign_id != run.campaign_id:
            raise ValueError("Node input campaign does not match workflow run.")
        if node_input.generation_id != run.generation_id:
            raise ValueError("Node input generation does not match workflow run.")
        if node_input.workflow_run_id != run.id:
            raise ValueError("Node input workflow run does not match state.")
        if node_input.target_country_code.upper() != run.country_code.upper():
            raise ValueError("Node input country does not match workflow run.")
        if prompt_id is not None and prompt_version is not None:
            prompt = services.prompts.load(prompt_id, prompt_version)
            if prompt.prompt_id != prompt_id or prompt.version != prompt_version:
                raise ValueError(
                    "Loaded prompt identity does not match requested version."
                )
            if (
                hashlib.sha256(prompt.content.encode("utf-8")).hexdigest()
                != prompt.content_hash
            ):
                raise ValueError("Loaded prompt content hash is invalid.")
        service_version = services.research.service_version(node_id)
        artifact_ids = list((state.get("workflow_artifact_ids") or {}).values())
        attempt = services.persistence.begin_attempt(
            run=run,
            node_id=node_id,
            input_hash=canonical_hash(
                {
                    "input": node_input.model_dump(mode="json"),
                    "prompt_id": prompt.prompt_id if prompt else None,
                    "prompt_version": prompt.version if prompt else None,
                    "prompt_hash": prompt.content_hash if prompt else None,
                }
            ),
            input_artifact_ids=artifact_ids,
            service_version=service_version,
        )
        persisted_prompt_id = (
            f"{prompt.prompt_id}@v{prompt.version}" if prompt else None
        )
        attempt.prompt_id = persisted_prompt_id
        attempt.prompt_hash = prompt.content_hash if prompt else None
        execution = CampaignNodeExecution.model_validate(
            await execute(node_input, prompt)
        )
        if execution.service_version != service_version:
            raise ValueError(
                "Node execution service version changed during the attempt."
            )
        result = result_type.model_validate(execution.output)
        _validate_citations(node_input, result, execution)
        _validate_result_invariants(result)
        payload = result.model_dump(mode="json")
        warnings = list(getattr(result, "warnings", []))
        warnings.extend(list(getattr(result, "unknowns", [])))
        warnings.extend(list(getattr(result, "limitations", [])))
        status = getattr(result, "status", None)
        if status in {"unavailable", "unverified", "insufficient_evidence", "blocked"}:
            warnings.append(f"Node result status: {status}.")
        evidence = _evidence_references(node_input, result, execution)
        artifact = services.persistence.save_artifact(
            run=run,
            attempt=attempt,
            payload=payload,
            schema_version=schema_version,
            evidence=evidence,
            claims=[item.model_dump(mode="json") for item in execution.claims],
            warnings=warnings,
            provider=execution.provider,
            model_version=execution.model_version,
            prompt_id=persisted_prompt_id,
            prompt_hash=prompt.content_hash if prompt else None,
            usage=execution.usage.model_dump(mode="json", exclude_none=True),
        )
        return _node_result(
            node_id=node_id,
            result=result,
            artifact=artifact,
        )
    except Exception as exc:
        if attempt is None:
            attempt = services.persistence.begin_attempt(
                run=run,
                node_id=node_id,
                input_hash=fallback_hash,
                input_artifact_ids=list(
                    (state.get("workflow_artifact_ids") or {}).values()
                ),
                service_version=service_version,
            )
        if execution is not None:
            attempt.provider = execution.provider
            attempt.model_version = execution.model_version
            attempt.usage = execution.usage.model_dump(mode="json", exclude_none=True)
        provider = getattr(exc, "provider", None)
        model_version = getattr(exc, "model_version", None)
        if isinstance(provider, str):
            attempt.provider = provider[:64]
        if isinstance(model_version, str):
            attempt.model_version = model_version[:128]
        usage = getattr(exc, "usage", None)
        if isinstance(usage, CampaignNodeUsage):
            attempt.usage = usage.model_dump(mode="json", exclude_none=True)
        services.persistence.fail_attempt(
            attempt, code=_failure_code(exc), message=_failure_message(exc)
        )
        raise
