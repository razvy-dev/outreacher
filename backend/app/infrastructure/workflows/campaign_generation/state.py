from typing import Annotated, Any, TypedDict
from uuid import UUID

from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    LocalizedCampaignDraft,
    LocalizedShortDraft,
)


def merge_node_maps(
    left: dict[str, Any] | None, right: dict[str, Any] | None
) -> dict[str, Any]:
    """Merge disjoint branch outputs; reject conflicting writes to one node key."""
    merged = dict(left or {})
    for key, value in (right or {}).items():
        if key in merged and merged[key] != value:
            raise ValueError(f"Conflicting parallel writes for campaign node {key}.")
        merged[key] = value
    return merged


class CampaignGenerationState(TypedDict, total=False):
    generation_input: CountryGenerationInput
    workflow_run_id: UUID
    workflow_artifact_ids: Annotated[dict[str, UUID], merge_node_maps]
    node_outputs: Annotated[dict[str, dict[str, Any]], merge_node_maps]
    current_stage: str
    stage_errors: dict[str, str]
    workflow_budget: dict[str, int]
    campaign_draft: LocalizedCampaignDraft
    short_drafts: dict[UUID, LocalizedShortDraft]
    failed_short_errors: dict[UUID, str]
