"""Typed LangGraph state and reducers for the composed campaign pipeline.

Reducers are chosen so parallel supersteps never raise ``InvalidUpdateError``:

- ``workflow_artifact_ids`` / ``node_outputs``: per-node-key last write wins.
  Parallel branches write disjoint node keys; the bounded revision loop
  (N18 -> N16/N17) and the single N24 rerender pass (-> N22/N23) legitimately
  overwrite keys of nodes that run again.
- ``stage_errors``: dict merge; a ``None`` value removes a key.
- ``current_stage`` / ``resume_from``: last write wins (several parallel nodes
  report their own id as ``current_stage``).
- ``revision_count`` / ``rerender_count``: additive counters.
"""

import operator
from typing import Annotated, Any, TypedDict
from uuid import UUID

from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    LocalizedCampaignDraft,
    LocalizedShortDraft,
)
from app.modules.cultural_guardrails.schemas import (
    CalendarFitAssessment,
    CulturalRiskAssessment,
    GuardrailBundle,
)


def merge_node_maps(
    left: dict[str, Any] | None, right: dict[str, Any] | None
) -> dict[str, Any]:
    """Merge node-keyed maps; the newest write for a node key wins."""
    merged = dict(left or {})
    merged.update(right or {})
    return merged


def merge_stage_errors(
    left: dict[str, str] | None, right: dict[str, str | None] | None
) -> dict[str, str]:
    """Merge node error codes; a ``None`` value clears that node's error."""
    merged = dict(left or {})
    for key, value in (right or {}).items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = value
    return merged


def last_write(left: str | None, right: str | None) -> str | None:
    """Keep the most recent value written in a superstep (parallel-safe)."""
    return right if right is not None else left


class CampaignGenerationState(TypedDict, total=False):
    generation_input: CountryGenerationInput
    workflow_run_id: UUID
    workflow_artifact_ids: Annotated[dict[str, UUID], merge_node_maps]
    node_outputs: Annotated[dict[str, dict[str, Any]], merge_node_maps]
    current_stage: Annotated[str | None, last_write]
    stage_errors: Annotated[dict[str, str], merge_stage_errors]
    workflow_budget: dict[str, int]
    # Graph routing keys owned by graph composition (never written by nodes).
    resume_from: Annotated[str | None, last_write]
    revision_count: Annotated[int, operator.add]
    rerender_count: Annotated[int, operator.add]
    # Legacy two-node graph keys (kept for type compatibility of older scripts).
    campaign_draft: LocalizedCampaignDraft
    short_drafts: dict[UUID, LocalizedShortDraft]
    failed_short_errors: dict[UUID, str]
    cultural_assessment: CulturalRiskAssessment
    calendar_assessment: CalendarFitAssessment
    guardrail_bundle: GuardrailBundle
    short_cultural_assessments: dict[UUID, CulturalRiskAssessment]
    blocked_short_ids: list[UUID]
