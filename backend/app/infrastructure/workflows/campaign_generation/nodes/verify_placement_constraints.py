"""N11: verify current placement rules or persist an explicit unknown result."""

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.nodes.research_contracts import (
    CampaignNodeExecution,
    PlacementRulesResult,
)
from app.infrastructure.workflows.campaign_generation.nodes.research_node_runtime import (
    PersistedResearchNodeServices,
    execute_research_node,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)


def _n01_selection(state: CampaignGenerationState) -> tuple[str | None, str | None]:
    outputs = state.get("node_outputs") or {}
    intake = outputs.get("N01")
    if not isinstance(intake, dict):
        return None, None
    snapshot = intake.get("snapshot")
    if isinstance(snapshot, dict):
        intake = snapshot
    platform = intake.get("platform", intake.get("selected_platform"))
    placement = intake.get("placement", intake.get("selected_placement"))
    if isinstance(platform, str):
        platform = platform.strip().lower()
    else:
        platform = None
    if platform not in {"instagram", "tiktok"}:
        platform = None
    if not isinstance(placement, str) or not placement.strip():
        placement = None
    else:
        placement = placement.strip()[:64]
    return platform, placement


def build_verify_placement_constraints_node(
    services: PersistedResearchNodeServices,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def verify_placement_constraints(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        async def prepare_input(
            current_state: CampaignGenerationState,
        ) -> Any:
            node_input = await services.research.prepare_n11_input(current_state)
            platform, placement = _n01_selection(current_state)
            return node_input.model_copy(
                update={"platform": platform, "placement": placement}
            )

        async def verify(node_input: Any, _prompt: Any) -> CampaignNodeExecution:
            if node_input.platform is None or node_input.placement is None:
                result = PlacementRulesResult(
                    status="unverified",
                    platform=node_input.platform,
                    placement=node_input.placement,
                    constraints=[],
                    warnings=[
                        "Platform or placement is not selected in the campaign snapshot."
                    ],
                )
                return CampaignNodeExecution(
                    output=result.model_dump(mode="json"),
                    service_version=services.research.service_version("N11"),
                )
            return await services.research.verify_placement_constraints(node_input)

        return await execute_research_node(
            state,
            services=services,
            node_id="N11",
            schema_version="n11-placement-rules-v1",
            result_type=PlacementRulesResult,
            prepare_input=prepare_input,
            execute=verify,
        )

    return verify_placement_constraints
