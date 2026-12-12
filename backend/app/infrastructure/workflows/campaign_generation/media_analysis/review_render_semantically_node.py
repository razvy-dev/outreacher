"""N23 graph node: advisory whole-video semantic review of the rendered MP4.

Alex's ``review_render_semantically()`` is frame-sample based (it strips any
issue not at a sampled frame timestamp) and uses ``critical/warning/info``
severities without a category; the roadmap contract for the composed graph needs
whole-video, time-located issues with ``critical/major/minor`` severity and a
category, so this node persists ``contracts.NormalizedRenderReview`` instead. It
keeps Alex's rule that a review with no issues is ``review_required``, never
``clear``.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.media_analysis.contracts import (
    WireRenderReview,
    normalize_render_review,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.gemini_media_service import (
    SERVICE_VERSION as GEMINI_SERVICE_VERSION,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.gemini_media_service import (
    GeminiMediaAnalysisService,
    MediaAnalysisError,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.node_support import (
    find_asset_by_id,
    save_failure,
    save_success,
    save_unavailable,
    upstream_artifact_ids,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.service_factory import (
    build_media_service,
    media_model_for,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

logger = logging.getLogger(__name__)

NODE_ID = "N23"
PROMPT_ID = "campaign_generation.review_render_semantically"
PROMPT_VERSION = "1.0"
SERVICE_VERSION = f"media_analysis.review_render.1+gemini.{GEMINI_SERVICE_VERSION}"
_RENDER_NODES = ("N24", "N21")
_MAX_CONTEXT_CHARS = 24_000


def _select_render(state: CampaignGenerationState) -> tuple[str, dict[str, Any]] | None:
    outputs = state.get("node_outputs") or {}
    for node_id in _RENDER_NODES:
        video = (outputs.get(node_id) or {}).get("video")
        if isinstance(video, dict) and video.get("asset_id"):
            return node_id, video
    return None


def _bounded_json(value: Any) -> Any:
    """Keep the prompt context bounded; oversized payloads become a truncated string."""
    if value is None:
        return None
    text = json.dumps(value, ensure_ascii=False, default=str)
    return value if len(text) <= _MAX_CONTEXT_CHARS else text[:_MAX_CONTEXT_CHARS]


def build_review_render_semantically_graph_node(
    deps: CampaignGraphDeps,
    *,
    service: GeminiMediaAnalysisService | None = None,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def node(state: CampaignGenerationState) -> dict[str, Any]:
        outputs = state.get("node_outputs") or {}
        generation_input = state.get("generation_input")
        selected = _select_render(state)
        plan = outputs.get("N15")
        copy = outputs.get("N14")
        prompt = deps.prompts.load(PROMPT_ID, PROMPT_VERSION)
        model = service.model if service else media_model_for(deps)
        render_node, video = selected if selected else (None, {})
        input_hash = canonical_hash(
            {
                "node": NODE_ID,
                "service_version": SERVICE_VERSION,
                "model": model,
                "prompt_hash": prompt.content_hash,
                "render_node": render_node,
                "render_asset_id": video.get("asset_id"),
                "render_checksum": video.get("checksum"),
                "plan_hash": canonical_hash(plan) if plan else None,
                "copy_hash": canonical_hash(copy) if copy else None,
                "target_country": (
                    generation_input.target_country_code if generation_input else None
                ),
                "target_language": (
                    generation_input.target_language_code if generation_input else None
                ),
            }
        )
        attempt = deps.persistence.begin_attempt(
            run=deps.run,
            node_id=NODE_ID,
            input_hash=input_hash,
            input_artifact_ids=upstream_artifact_ids(
                state, *_RENDER_NODES, "N14", "N15"
            ),
            service_version=SERVICE_VERSION,
        )
        if selected is None:
            return save_unavailable(deps, attempt, NODE_ID, "no_render")
        render_ref = {
            "render_node": render_node,
            "render_asset_id": str(video.get("asset_id")),
            "render_checksum": video.get("checksum"),
        }
        analyzer = service or build_media_service(deps)
        if analyzer is None:
            return save_unavailable(
                deps, attempt, NODE_ID, "provider_unavailable", **render_ref
            )
        try:
            asset = find_asset_by_id(deps, video.get("asset_id"))
            if asset is None:
                return save_failure(
                    deps,
                    attempt,
                    NODE_ID,
                    code="render_asset_not_found",
                    message="Render asset not found for this organization.",
                    **render_ref,
                )
            deps.work_dir.mkdir(parents=True, exist_ok=True)
            path = deps.work_dir / f"render-{asset.id}.mp4"
            if not path.exists() or path.stat().st_size == 0:
                data = await deps.storage.download_bytes(key=asset.storage_key)
                tmp = path.with_suffix(".part")
                tmp.write_bytes(data)
                tmp.replace(path)
            duration_ms = video.get("duration_ms") or asset.duration
            context = {
                "target_country_code": (
                    generation_input.target_country_code if generation_input else None
                ),
                "target_country_name": (
                    generation_input.target_country_name if generation_input else None
                ),
                "target_language_code": (
                    generation_input.target_language_code if generation_input else None
                ),
                "target_language_name": (
                    generation_input.target_language_name if generation_input else None
                ),
                "source_language_code": (
                    generation_input.source_language_code if generation_input else None
                ),
                "objective": generation_input.objective if generation_input else None,
                "render_duration_ms": duration_ms,
                "approved_plan": _bounded_json(plan),
                "localized_copy": _bounded_json(copy),
            }
            result = await analyzer.analyze_video(
                video_path=path,
                instructions=prompt.content,
                context="Context JSON:\n" + json.dumps(context, ensure_ascii=False),
                response_model=WireRenderReview,
            )
            review = normalize_render_review(result.output, duration_ms=duration_ms)
            warnings = list(review.warnings)
            if plan is None:
                warnings.append("Approved plan (N15) unavailable; reviewed without it.")
            if copy is None:
                warnings.append(
                    "Localized copy (N14) unavailable; reviewed without it."
                )
            payload: dict[str, Any] = {
                **review.model_dump(mode="json"),
                **render_ref,
                "warnings": warnings,
                "issue_counts": {
                    sev: sum(1 for i in review.issues if i.severity == sev)
                    for sev in ("critical", "major", "minor")
                },
                "provider": result.provider,
                "model_version": result.model_version,
                "prompt_id": prompt.prompt_id,
                "prompt_version": prompt.version,
            }
            return save_success(
                deps,
                attempt,
                NODE_ID,
                payload,
                warnings=warnings,
                provider=result.provider,
                model_version=result.model_version,
                prompt_id=f"{prompt.prompt_id}@v{prompt.version}",
                prompt_hash=prompt.content_hash,
                usage=result.usage.as_dict(),
            )
        except (MediaAnalysisError, AppError) as exc:
            logger.warning("n23_semantic_review_failed code=%s", exc.code)
            return save_failure(
                deps,
                attempt,
                NODE_ID,
                code=exc.code,
                message="Semantic render review failed.",
                **render_ref,
            )
        except Exception:
            logger.exception("n23_semantic_review_error")
            return save_failure(
                deps,
                attempt,
                NODE_ID,
                code="semantic_review_error",
                message="Semantic render review failed unexpectedly.",
                **render_ref,
            )

    return node
