"""N07: fetch permitted target-market evidence and persist provenance."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.artifacts import EvidenceReference
from app.infrastructure.workflows.campaign_generation.models import CampaignWorkflowRun
from app.infrastructure.workflows.campaign_generation.nodes.evidence_contracts import (
    REQUIRED_RESEARCH_AREAS,
    CampaignEvidenceServices,
    EvidenceNodeState,
    MarketEvidenceResult,
    MarketResearchAreaResult,
    MarketResearchInput,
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

NODE_ID = "N07"
SERVICE_VERSION = "campaign-evidence-n07-v2"


def _n06_output(state: EvidenceNodeState) -> ResearchPlanResult:
    raw = state.get("node_outputs", {}).get("N06")
    if raw is None:
        raise ValueError("N07 requires the persisted N06 research plan output")
    return ResearchPlanResult.model_validate(raw)


def _unavailable_result(message: str) -> MarketEvidenceResult:
    return MarketEvidenceResult(
        areas=[
            MarketResearchAreaResult(area=area, status="unknown", reason=message)
            for area in REQUIRED_RESEARCH_AREAS
        ],
        warnings=[message],
    )


def _compact_output(result: MarketEvidenceResult) -> dict[str, Any]:
    payload = result.model_dump(mode="json")
    for source in payload["sources"]:
        source["excerpt"] = (
            source["excerpt"][:300] if source.get("excerpt") is not None else None
        )
        source["title"] = source["title"][:200]
        source["publisher"] = source["publisher"][:160]
        source["url"] = source["url"][:500]
        source["content_hash"] = source.get("content_hash")
        source["evidence_role"] = source.get("evidence_role", "general")
        source["paid_organic"] = source.get("paid_organic", "unknown")
    return payload


def build_research_market_evidence_node(
    services: CampaignEvidenceServices,
    persistence: WorkflowPersistencePort,
    run: CampaignWorkflowRun,
) -> Callable[[EvidenceNodeState], Awaitable[dict[str, Any]]]:
    """Build the N07 orchestration node around injected search/fetch services."""

    async def research_market_evidence(
        state: EvidenceNodeState,
    ) -> dict[str, Any]:
        validate_run_state(state, run)
        generation_input = state["generation_input"]
        plan = _n06_output(state)
        request = MarketResearchInput(
            organization_id=generation_input.organization_id,
            campaign_id=generation_input.campaign_id,
            generation_id=generation_input.generation_id,
            source_country_code=generation_input.source_country_code,
            target_country_code=generation_input.target_country_code,
            target_language_code=generation_input.target_language_code,
            plan=plan,
            remaining_queries=min(
                20, remaining_budget(persistence, run, state, "queries")
            ),
            remaining_fetches=min(
                40, remaining_budget(persistence, run, state, "fetches")
            ),
        )
        upstream_ids = input_artifact_ids(state, ("N05", "N06"))
        attempt = begin_node_attempt(
            persistence=persistence,
            run=run,
            node_id=NODE_ID,
            request=request,
            upstream_ids=upstream_ids,
            service_version=SERVICE_VERSION,
        )
        active_attempt = attempt
        service_error_code: str | None = None
        query_budget_entry = None
        fetch_budget_entry = None
        provider_started = False
        try:
            if request.target_language_code is None:
                result = _unavailable_result(
                    "Target language has not been explicitly selected; language-specific market research is unknown."
                )
            elif plan.status != "planned":
                result = _unavailable_result(
                    "Research planning was blocked by the remaining run budget."
                )
            elif (
                request.remaining_queries < plan.query_count()
                or request.remaining_fetches < 1
            ):
                result = _unavailable_result(
                    "Market evidence was not fetched because the remaining run query/fetch budget is insufficient."
                )
            else:
                query_budget_entry = persistence.reserve_budget(
                    run_id=run.id,
                    node_id=NODE_ID,
                    resource="queries",
                    amount=plan.query_count(),
                )
                fetch_budget_entry = persistence.reserve_budget(
                    run_id=run.id,
                    node_id=NODE_ID,
                    resource="fetches",
                    amount=request.remaining_fetches,
                )
                provider_started = True
                result = await services.research_market_evidence(request)
                if len(result.sources) > request.remaining_fetches:
                    raise ValueError(
                        "research service exceeded the remaining fetch budget"
                    )
                if result.metadata.queries > request.remaining_queries:
                    raise ValueError(
                        "research service exceeded the remaining query budget"
                    )
                if result.metadata.fetches > request.remaining_fetches:
                    raise ValueError(
                        "research service exceeded the remaining fetch budget"
                    )
                planned_queries = {
                    query
                    for item in plan.required_areas
                    if item.query is not None
                    for query in [item.query]
                } | {item.query for item in plan.gap_followups}
                if any(
                    failure.query not in planned_queries
                    for failure in result.access_failures
                ):
                    raise ValueError(
                        "research service returned a failure for an unplanned query"
                    )
                if any(
                    source.area not in REQUIRED_RESEARCH_AREAS
                    for source in result.sources
                ):
                    raise ValueError(
                        "research service returned an unknown research area"
                    )
                persistence.settle_budget(
                    entry_id=query_budget_entry.id,
                    consumed=result.metadata.queries,
                )
                query_budget_entry = None
                persistence.settle_budget(
                    entry_id=fetch_budget_entry.id,
                    consumed=result.metadata.fetches,
                )
                fetch_budget_entry = None
        except Exception as exc:
            consumed_reservation = "reserved" if provider_started else "unused"
            if query_budget_entry is not None:
                persistence.settle_budget(
                    entry_id=query_budget_entry.id,
                    consumed=(
                        query_budget_entry.reserved
                        if consumed_reservation == "reserved"
                        else 0
                    ),
                )
            if fetch_budget_entry is not None:
                persistence.settle_budget(
                    entry_id=fetch_budget_entry.id,
                    consumed=(
                        fetch_budget_entry.reserved
                        if consumed_reservation == "reserved"
                        else 0
                    ),
                )
            safe_fail(persistence, attempt, exc, "market_research_failed")
            service_error_code = safe_error_code(exc, "market_research_failed")
            active_attempt = begin_node_attempt(
                persistence=persistence,
                run=run,
                node_id=NODE_ID,
                request=request,
                upstream_ids=upstream_ids,
                service_version=f"{SERVICE_VERSION}-fallback",
            )
            result = _unavailable_result(
                "Market research service failed; findings are unknown and no source was inferred."
            )

        evidence = [
            EvidenceReference(
                kind="source",
                reference_id=str(source.source_record_id),
                content_hash=source.content_hash,
            )
            for source in result.sources
        ]
        warnings = list(result.warnings)
        if generation_input.target_language_code is None:
            warnings.append(
                "Target language is unknown because no user-selected language is present in the campaign snapshot."
            )
        if service_error_code is not None:
            warnings.append(f"Research error code: {service_error_code}.")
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

        return state_update(
            node_id=NODE_ID,
            artifact_id=artifact_id,
            output=_compact_output(result),
        )

    return research_market_evidence
