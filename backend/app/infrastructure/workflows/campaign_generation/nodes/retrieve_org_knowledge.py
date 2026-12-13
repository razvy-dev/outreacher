"""N05: retrieve current organization knowledge and persist its citations."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from app.infrastructure.workflows.campaign_generation.artifacts import EvidenceReference
from app.infrastructure.workflows.campaign_generation.models import CampaignWorkflowRun
from app.infrastructure.workflows.campaign_generation.nodes.evidence_contracts import (
    CampaignEvidenceServices,
    EvidenceNodeState,
    KnowledgeAreaResult,
    KnowledgeQuestion,
    KnowledgeRetrievalInput,
    KnowledgeRetrievalResult,
)
from app.infrastructure.workflows.campaign_generation.nodes.evidence_node_support import (
    begin_node_attempt,
    input_artifact_ids,
    remaining_budget,
    safe_error_code,
    safe_fail,
    save_node_result,
    state_update,
    validate_run_state,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistencePort,
)

NODE_ID = "N05"
SERVICE_VERSION = "campaign-evidence-n05-v1"
_QUESTIONS = (
    KnowledgeQuestion(
        key="brand_voice",
        question="What approved brand voice, tone, positioning, and messaging rules apply?",
    ),
    KnowledgeQuestion(
        key="product_claims",
        question="What product facts, features, proof points, and approved claims apply?",
    ),
    KnowledgeQuestion(
        key="audience",
        question="What approved audience, ICP, motivations, and exclusions apply?",
    ),
    KnowledgeQuestion(
        key="offer",
        question="What approved offer, price, CTA, guarantee, shipping, and availability facts apply?",
    ),
)


def build_retrieve_org_knowledge_node(
    services: CampaignEvidenceServices,
    persistence: WorkflowPersistencePort,
    run: CampaignWorkflowRun,
) -> Callable[[EvidenceNodeState], Awaitable[dict[str, Any]]]:
    """Build the N05 orchestration node around injected retrieval/persistence."""

    async def retrieve_org_knowledge(
        state: EvidenceNodeState,
    ) -> dict[str, Any]:
        validate_run_state(state, run)
        generation_input = state["generation_input"]
        n01 = state.get("node_outputs", {}).get("N01", {})
        product_ids: list[UUID] = []
        for item in n01.get("products", []) if isinstance(n01, dict) else []:
            try:
                product_ids.append(UUID(str(item["product_id"])))
            except (KeyError, TypeError, ValueError):
                continue
        available_calls = min(
            len(_QUESTIONS),
            remaining_budget(persistence, run, state, "model_calls"),
        )
        questions = list(_QUESTIONS[:available_calls])
        request = KnowledgeRetrievalInput(
            organization_id=generation_input.organization_id,
            target_country_code=generation_input.target_country_code,
            questions=questions or [_QUESTIONS[0]],
            remaining_model_calls=available_calls,
            selected_product_ids=product_ids[:20],
        )
        attempt = begin_node_attempt(
            persistence=persistence,
            run=run,
            node_id=NODE_ID,
            request=request,
            upstream_ids=input_artifact_ids(state, ("N01",)),
            service_version=SERVICE_VERSION,
        )
        budget_entry = None
        active_attempt = attempt
        service_error_code: str | None = None
        try:
            if not questions:
                result = KnowledgeRetrievalResult(
                    organization_id=generation_input.organization_id,
                    index_revision=0,
                    index_stale=True,
                    stale_sources_excluded=0,
                    areas=[KnowledgeAreaResult(key="brand_voice")],
                    warnings=[
                        "Organization knowledge was not queried because the run has no remaining model-call budget."
                    ],
                )
            else:
                budget_entry = persistence.reserve_budget(
                    run_id=run.id,
                    node_id=NODE_ID,
                    resource="model_calls",
                    amount=len(questions),
                )
                result = await services.retrieve_org_knowledge(request)
                if result.organization_id != generation_input.organization_id:
                    raise ValueError(
                        "knowledge service returned a different organization"
                    )
                expected_keys = {item.key for item in questions}
                actual_keys = {item.key for item in result.areas}
                if actual_keys != expected_keys:
                    raise ValueError(
                        "knowledge service returned unexpected question areas"
                    )
                if (
                    sum(len(area.citations) for area in result.areas)
                    > len(questions) * 5
                ):
                    raise ValueError("knowledge service exceeded citation bounds")
                if result.metadata.model_calls > len(questions):
                    raise ValueError(
                        "knowledge service exceeded the model-call reservation"
                    )
                persistence.settle_budget(
                    entry_id=budget_entry.id,
                    consumed=result.metadata.model_calls,
                )
                budget_entry = None
        except Exception as exc:
            if budget_entry is not None:
                persistence.settle_budget(
                    entry_id=budget_entry.id,
                    consumed=budget_entry.reserved,
                )
            safe_fail(persistence, attempt, exc, "organization_knowledge_unavailable")
            service_error_code = safe_error_code(
                exc, "organization_knowledge_unavailable"
            )
            active_attempt = begin_node_attempt(
                persistence=persistence,
                run=run,
                node_id=NODE_ID,
                request=request,
                upstream_ids=input_artifact_ids(state, ("N01",)),
                service_version=f"{SERVICE_VERSION}-fallback",
            )
            result = KnowledgeRetrievalResult(
                organization_id=generation_input.organization_id,
                index_revision=0,
                index_stale=True,
                stale_sources_excluded=0,
                areas=[KnowledgeAreaResult(key=item.key) for item in questions]
                or [KnowledgeAreaResult(key="brand_voice")],
                warnings=[
                    "Organization knowledge retrieval is unavailable; downstream strategy must treat these facts as unknown."
                ],
            )

        evidence = [
            EvidenceReference(
                kind="knowledge_passage",
                reference_id=str(citation.passage_id),
            )
            for area in result.areas
            for citation in area.citations
        ]
        warnings = list(result.warnings)
        if result.index_stale:
            warnings.append("Organization knowledge index is stale or incomplete.")
        if service_error_code is not None:
            warnings.append(f"Retrieval error code: {service_error_code}.")
        try:
            artifact_id = save_node_result(
                persistence=persistence,
                run=run,
                attempt=active_attempt,
                result=result,
                metadata=result.metadata,
                evidence=evidence,
                warnings=warnings,
            )
        except Exception as exc:
            safe_fail(
                persistence, active_attempt, exc, "workflow_artifact_persist_failed"
            )
            raise

        compact_output = result.model_dump(mode="json")
        for area in compact_output["areas"]:
            for citation in area["citations"]:
                citation["excerpt"] = citation["excerpt"][:300]
        return state_update(
            node_id=NODE_ID,
            artifact_id=artifact_id,
            output=compact_output,
        )

    return retrieve_org_knowledge
