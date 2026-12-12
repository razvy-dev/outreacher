"""N22 full-decode and deterministic rendered-video QA orchestration."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.nodes.persisted_validation import (
    execute_and_persist_validation,
)
from app.infrastructure.workflows.campaign_generation.nodes.validation_contracts import (
    CampaignMediaValidationServices,
    TechnicalRenderQAResult,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistencePort,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)


def build_validate_render_technically_node(
    services: CampaignMediaValidationServices,
    persistence: WorkflowPersistencePort,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def validate_render_technically(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        run = persistence.get_run(state["workflow_run_id"])

        async def execute() -> TechnicalRenderQAResult:
            return await services.validate_render_technically(state)

        return await execute_and_persist_validation(
            state=state,
            persistence=persistence,
            run=run,
            node_id="N22",
            result_type=TechnicalRenderQAResult,
            execute=execute,
        )

    return validate_render_technically
