"""N06: plan bounded market research from required areas and documented gaps."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.ai.prompts.document import CampaignGenerationPromptService
from app.infrastructure.workflows.campaign_generation.artifacts import EvidenceReference
from app.infrastructure.workflows.campaign_generation.models import CampaignWorkflowRun
from app.infrastructure.workflows.campaign_generation.nodes.evidence_contracts import (
    N06_PROMPT_ID,
    N06_PROMPT_VERSION,
    REQUIRED_RESEARCH_AREAS,
    CampaignEvidenceServices,
    DocumentedGap,
    EvidenceNodeState,
    KnowledgeRetrievalResult,
    ResearchAreaPlan,
    ResearchPlanInput,
    ResearchPlanResult,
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

NODE_ID = "N06"
SERVICE_VERSION = "campaign-evidence-n06-v1"


def _n05_output(state: EvidenceNodeState) -> KnowledgeRetrievalResult:
    raw = state.get("node_outputs", {}).get("N05")
    if raw is None:
        raise ValueError("N06 requires the persisted N05 organization context output")
    return KnowledgeRetrievalResult.model_validate(raw)


def _documented_gaps(result: KnowledgeRetrievalResult) -> list[DocumentedGap]:
    all_citations = [citation for area in result.areas for citation in area.citations]
    evidence_ids = [str(citation.passage_id) for citation in all_citations[:20]]
    gaps: list[DocumentedGap] = []
    if result.index_stale or not all_citations:
        for area in REQUIRED_RESEARCH_AREAS:
            gaps.append(
                DocumentedGap(
                    gap_id=f"org-context:{area}",
                    area=area,
                    reason=(
                        "Organization knowledge is missing or stale, so local research must not assume approved context."
                    ),
                    evidence_ids=evidence_ids,
                )
            )
    else:
        audience_citations = next(
            (item.citations for item in result.areas if item.key == "audience"), []
        )
        if not audience_citations:
            gaps.extend(
                [
                    DocumentedGap(
                        gap_id="audience-context-missing",
                        area="audience",
                        reason="No applicable organization audience passages were retrieved.",
                    ),
                    DocumentedGap(
                        gap_id="interests-context-missing",
                        area="interests",
                        reason="No applicable organization audience passages were retrieved.",
                    ),
                ]
            )
        offer_citations = next(
            (item.citations for item in result.areas if item.key == "offer"), []
        )
        if not offer_citations:
            gaps.append(
                DocumentedGap(
                    gap_id="offer-context-missing",
                    area="offer_fit",
                    reason="No approved offer details were retrieved; commercial facts must remain unknown until verified.",
                )
            )
    return gaps


def _budget_exhausted_result() -> ResearchPlanResult:
    return ResearchPlanResult(
        status="budget_exhausted",
        required_areas=[
            ResearchAreaPlan(
                area=area,
                rationale="This required research area remains unverified because the run budget is exhausted.",
                query=None,
            )
            for area in REQUIRED_RESEARCH_AREAS
        ],
        warnings=[
            "No research queries were planned because query or model-call budget is insufficient."
        ],
    )


def build_plan_research_node(
    services: CampaignEvidenceServices,
    persistence: WorkflowPersistencePort,
    run: CampaignWorkflowRun,
    prompts: CampaignGenerationPromptService,
) -> Callable[[EvidenceNodeState], Awaitable[dict[str, Any]]]:
    """Build the N06 orchestration node around injected planner/persistence."""

    async def plan_research(state: EvidenceNodeState) -> dict[str, Any]:
        validate_run_state(state, run)
        generation_input = state["generation_input"]
        n05 = _n05_output(state)
        remaining_queries = min(
            20, remaining_budget(persistence, run, state, "queries")
        )
        remaining_model_calls = remaining_budget(persistence, run, state, "model_calls")
        request = ResearchPlanInput(
            organization_id=generation_input.organization_id,
            campaign_id=generation_input.campaign_id,
            generation_id=generation_input.generation_id,
            source_country_code=generation_input.source_country_code,
            target_country_code=generation_input.target_country_code,
            target_country_name=generation_input.target_country_name,
            target_language_code=generation_input.target_language_code,
            objective=generation_input.objective,
            source_copy=generation_input.original_text,
            product_context=generation_input.product_context,
            organization_context=[
                citation for area in n05.areas for citation in area.citations
            ][:25],
            index_stale=n05.index_stale,
            documented_gaps=_documented_gaps(n05),
            remaining_queries=remaining_queries,
            remaining_model_calls=remaining_model_calls,
        )
        upstream_ids = input_artifact_ids(state, ("N05",))
        attempt = begin_node_attempt(
            persistence=persistence,
            run=run,
            node_id=NODE_ID,
            request=request,
            upstream_ids=upstream_ids,
            service_version=SERVICE_VERSION,
        )
        active_attempt = attempt
        prompt = None
        service_error_code: str | None = None
        model_budget_entry = None
        token_budget_entry = None
        token_reservation = 0
        provider_started = False
        try:
            if (
                remaining_queries < len(REQUIRED_RESEARCH_AREAS)
                or remaining_model_calls < 1
            ):
                result = _budget_exhausted_result()
            else:
                prompt = prompts.load(N06_PROMPT_ID, N06_PROMPT_VERSION)
                if (
                    prompt.prompt_id != N06_PROMPT_ID
                    or prompt.version != N06_PROMPT_VERSION
                ):
                    raise ValueError(
                        "prompt service returned an unexpected prompt version"
                    )
                remaining_tokens = remaining_budget(persistence, run, state, "tokens")
                request_bytes = len(request.model_dump_json().encode("utf-8"))
                prompt_bytes = len(prompt.content.encode("utf-8"))
                token_reservation = (request_bytes + prompt_bytes + 1) // 2 + 3000
                if token_reservation > remaining_tokens:
                    result = _budget_exhausted_result().model_copy(
                        update={
                            "warnings": [
                                "No research plan was generated because the remaining token budget cannot cover the bounded request."
                            ]
                        }
                    )
                else:
                    model_budget_entry = persistence.reserve_budget(
                        run_id=run.id,
                        node_id=NODE_ID,
                        resource="model_calls",
                        amount=1,
                    )
                    token_budget_entry = persistence.reserve_budget(
                        run_id=run.id,
                        node_id=NODE_ID,
                        resource="tokens",
                        amount=token_reservation,
                    )
                    provider_started = True
                    result = await services.plan_research(request, prompt)
                    token_usage = (
                        result.metadata.input_tokens + result.metadata.output_tokens
                    )
                    if (
                        result.metadata.model_calls > 1
                        or token_usage > token_reservation
                    ):
                        raise ValueError(
                            "research planner exceeded the provider budget reservation"
                        )
                    if result.query_count() > request.remaining_queries:
                        raise ValueError(
                            "research plan exceeded the available query budget"
                        )
                    gaps = {item.gap_id: item for item in request.documented_gaps}
                    if any(
                        item.gap_id not in gaps or gaps[item.gap_id].area != item.area
                        for item in result.gap_followups
                    ):
                        raise ValueError(
                            "research plan added a query without a matching documented gap"
                        )
                    persistence.settle_budget(
                        entry_id=model_budget_entry.id,
                        consumed=result.metadata.model_calls,
                    )
                    model_budget_entry = None
                    persistence.settle_budget(
                        entry_id=token_budget_entry.id,
                        consumed=token_usage,
                    )
                    token_budget_entry = None
        except Exception as exc:
            if model_budget_entry is not None:
                persistence.settle_budget(
                    entry_id=model_budget_entry.id,
                    consumed=(model_budget_entry.reserved if provider_started else 0),
                )
            if token_budget_entry is not None:
                persistence.settle_budget(
                    entry_id=token_budget_entry.id,
                    consumed=(token_budget_entry.reserved if provider_started else 0),
                )
            safe_fail(persistence, attempt, exc, "research_plan_failed")
            service_error_code = safe_error_code(exc, "research_plan_failed")
            active_attempt = begin_node_attempt(
                persistence=persistence,
                run=run,
                node_id=NODE_ID,
                request=request,
                upstream_ids=upstream_ids,
                service_version=f"{SERVICE_VERSION}-fallback",
            )
            result = ResearchPlanResult(
                status="unavailable",
                required_areas=[
                    ResearchAreaPlan(
                        area=area,
                        rationale="This required research area remains unknown because bounded planning was unavailable.",
                        query=None,
                    )
                    for area in REQUIRED_RESEARCH_AREAS
                ],
                warnings=[
                    "Research planning failed; downstream stages must treat market evidence as unknown."
                ],
            )

        evidence = [
            EvidenceReference(
                kind="knowledge_passage",
                reference_id=str(citation.passage_id),
            )
            for citation in request.organization_context
        ]
        warnings = list(result.warnings)
        if request.target_language_code is None:
            warnings.append(
                "Target language has not been explicitly selected; language-specific research remains unknown."
            )
        if service_error_code is not None:
            warnings.append(f"Planner error code: {service_error_code}.")
        try:
            artifact_id = save_node_result(
                persistence=persistence,
                run=run,
                attempt=active_attempt,
                result=result,
                metadata=result.metadata,
                evidence=evidence,
                warnings=warnings,
                prompt_id=prompt.prompt_id if prompt is not None else None,
                prompt_hash=prompt.content_hash if prompt is not None else None,
            )
        except Exception as exc:
            safe_fail(
                persistence, active_attempt, exc, "workflow_artifact_persist_failed"
            )
            raise

        return state_update(
            node_id=NODE_ID,
            artifact_id=artifact_id,
            output=result.model_dump(mode="json"),
        )

    return plan_research
