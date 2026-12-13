"""N02 graph node: inspect the run's focus Short (ffprobe + scene detection)."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.media_analysis.contracts import (
    indexed_scene_candidates,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.node_support import (
    file_sha256,
    find_asset_by_storage_key,
    save_failure,
    save_success,
    save_unavailable,
)
from app.infrastructure.workflows.campaign_generation.nodes.inspect_source_media import (
    inspect_source_media,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
    ensure_local_source,
    focus_short,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

logger = logging.getLogger(__name__)

NODE_ID = "N02"
SERVICE_VERSION = "media_analysis.inspect.2"


def build_inspect_source_media_graph_node(
    deps: CampaignGraphDeps,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def node(state: CampaignGenerationState) -> dict[str, Any]:
        short = focus_short(state)
        asset = find_asset_by_storage_key(deps, short.storage_key) if short else None
        input_hash = canonical_hash(
            {
                "node": NODE_ID,
                "service_version": SERVICE_VERSION,
                "short_id": str(short.source_short_id) if short else None,
                "storage_key": short.storage_key if short else None,
                "asset_checksum": asset.checksum if asset else None,
            }
        )
        attempt = deps.persistence.begin_attempt(
            run=deps.run,
            node_id=NODE_ID,
            input_hash=input_hash,
            service_version=SERVICE_VERSION,
        )
        if short is None:
            return save_unavailable(deps, attempt, NODE_ID, "no_source_media")
        source = {
            "source_short_id": str(short.source_short_id),
            "source_asset_id": str(asset.id) if asset else None,
        }
        try:
            path = await ensure_local_source(deps, short)
            checksum = asset.checksum if asset else file_sha256(path)
            inspection = await inspect_source_media(path)
            probe = inspection.probe
            video = probe.video
            warnings = list(inspection.warnings)
            if asset is None:
                warnings.append("Source asset row not found for this organization.")
            scene_candidates = indexed_scene_candidates(
                [c.model_dump(mode="json") for c in inspection.scene_candidates],
                duration_ms=probe.duration_ms,
            )
            payload: dict[str, Any] = {
                "status": "completed",
                **source,
                "checksum": checksum,
                "metadata": probe.model_dump(mode="json"),
                "duration_ms": probe.duration_ms,
                "width": video.width if video else None,
                "height": video.height if video else None,
                "fps": video.fps if video else None,
                "has_audio": probe.has_audio,
                "scene_candidates": scene_candidates,
                "representative_timestamps_ms": [
                    int(c.get("representative_frame_ms", c["start_ms"]))
                    for c in scene_candidates
                ],
                "scene_detection": {"method": "ffmpeg_scene", "threshold": 0.35},
                "warnings": warnings,
            }
            return save_success(
                deps,
                attempt,
                NODE_ID,
                payload,
                warnings=warnings,
                provider="ffmpeg",
                model_version=SERVICE_VERSION,
                usage={"source_bytes": probe.size_bytes},
            )
        except AppError as exc:
            logger.warning("n02_inspection_failed code=%s", exc.code)
            return save_failure(
                deps,
                attempt,
                NODE_ID,
                code=exc.code,
                message="Source media inspection failed.",
                **source,
            )
        except Exception:
            logger.exception("n02_inspection_error")
            return save_failure(
                deps,
                attempt,
                NODE_ID,
                code="source_inspection_error",
                message="Source media inspection failed unexpectedly.",
                **source,
            )

    return node
