from typing import Any, TypedDict
from uuid import UUID

from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    LocalizedCampaignDraft,
    LocalizedShortDraft,
)


class CampaignGenerationState(TypedDict, total=False):
    generation_input: CountryGenerationInput
    workflow_run_id: UUID
    workflow_artifact_ids: dict[str, UUID]
    node_outputs: dict[str, dict[str, Any]]
    current_stage: str
    stage_errors: dict[str, str]
    workflow_budget: dict[str, int]
    campaign_draft: LocalizedCampaignDraft
    short_drafts: dict[UUID, LocalizedShortDraft]
    failed_short_errors: dict[UUID, str]
