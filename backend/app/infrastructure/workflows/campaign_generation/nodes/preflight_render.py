"""N16 deterministic render preflight orchestration."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.nodes.persisted_validation import (
    execute_and_persist_validation,
)
from app.infrastructure.workflows.campaign_generation.nodes.validation_contracts import (
    CampaignMediaValidationServices,
    RenderPreflightResult,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistencePort,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)


def build_preflight_render_node(
    services: CampaignMediaValidationServices,
    persistence: WorkflowPersistencePort,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def preflight_render(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        run = persistence.get_run(state["workflow_run_id"])

        async def execute() -> RenderPreflightResult:
            return await services.preflight_render(state)

        return await execute_and_persist_validation(
            state=state,
            persistence=persistence,
            run=run,
            node_id="N16",
            result_type=RenderPreflightResult,
            execute=execute,
        )

    return preflight_render
