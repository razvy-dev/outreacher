"""Shared dependency container and node contract for the composed campaign graph.

Every graph node factory added for the end-to-end pipeline has the signature::

    def build_<node_name>_graph_node(
        deps: CampaignGraphDeps,
    ) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]

Node contract (all nodes):

- Read upstream data only from ``state["node_outputs"][<node id>]`` (validated
  JSON payloads) and ``state["generation_input"]``; never from another node's
  in-memory objects.
- Persist through ``deps.persistence`` (``begin_attempt`` -> ``save_artifact`` or
  ``fail_attempt``) before returning.
- On success return ``{"workflow_artifact_ids": {node_id: artifact.id},
  "node_outputs": {node_id: payload}}`` where ``payload`` is exactly the JSON
  payload that was persisted.
- When a provider/capability is unavailable, persist an explicit artifact whose
  payload has ``"status": "unavailable"`` and a ``"reason"`` code, and return it
  the same way so downstream nodes can see it. Only return ``"stage_errors":
  {node_id: CODE}`` for failures that must stop the route.
- Do not write ``current_stage``; graph composition owns routing keys.
- One workflow run covers one (country, source Short) pair. The Short is
  ``focus_short(state)`` below; media nodes work on that single video, so N16,
  N22, the final-output gate and N26 each see exactly one video.
- N15 persists ``{"edit_decision_list": <artifacts.EditDecisionList JSON>, ...}``.
  N16 (preflight) and the N21 compiler both consume that shared schema;
  ``strategy_id`` is the approved N12 artifact id.
- N21/N24 persist the rendered MP4 in ``save_artifact(assets=[{asset_id,
  checksum, mime}])`` and in the payload as ``"video": {"asset_id", "checksum",
  "mime", "duration_ms", "width", "height"}``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sqlmodel import Session

from app.infrastructure.ai.messages import AIClient
from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService
from app.infrastructure.storage import IStorageService
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistence,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryShortInput,
)


@dataclass(frozen=True)
class CampaignGraphDeps:
    """Per-run dependencies injected into every composed graph node."""

    session: Session
    persistence: WorkflowPersistence
    run: CampaignWorkflowRun
    ai: AIClient
    ai_provider: str
    ai_model: str
    gemini_api_key: str | None
    storage: IStorageService
    prompts: FileCampaignGenerationPromptService
    work_dir: Path


def focus_short(state: CampaignGenerationState) -> CountryShortInput | None:
    """The single source Short this run adapts (``generation_input.focus_short_id``).

    Falls back to the first Short when no focus id is set; returns None for a
    text-only campaign.
    """
    generation_input = state.get("generation_input")
    if generation_input is None or not generation_input.shorts:
        return None
    focus_id = getattr(generation_input, "focus_short_id", None)
    for short in generation_input.shorts:
        if focus_id is None or short.source_short_id == focus_id:
            return short
    return None


async def ensure_local_source(
    deps: CampaignGraphDeps, short: CountryShortInput
) -> Path:
    """Download the Short's private source video once into the run work dir."""
    deps.work_dir.mkdir(parents=True, exist_ok=True)
    path = deps.work_dir / f"source-{short.source_short_id}.mp4"
    if not path.exists() or path.stat().st_size == 0:
        data = await deps.storage.download_bytes(key=short.storage_key)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(path)
    return path
