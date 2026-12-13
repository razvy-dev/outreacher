"""N03 graph node: one Gemini multimodal pass -> timestamped speech + on-screen text.

Alex's ``transcribe_and_ocr()`` is built around separate audio-STT and per-frame
OCR ports; a single video-understanding call does not fit those ports, so this
node uses ``GeminiMediaAnalysisService`` and persists Alex's
``TranscriptOcrResult`` model as the payload core.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.media_analysis.contracts import (
    LOW_CONFIDENCE_THRESHOLD,
    OCR_BOX_FORMAT,
    WireTranscriptOcr,
    normalize_transcript_ocr,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.gemini_media_service import (
    SERVICE_VERSION as GEMINI_SERVICE_VERSION,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.gemini_media_service import (
    GeminiMediaAnalysisService,
    MediaAnalysisError,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.node_support import (
    find_asset_by_storage_key,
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
    ensure_local_source,
    focus_short,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

logger = logging.getLogger(__name__)

NODE_ID = "N03"
PROMPT_ID = "campaign_generation.transcribe_and_ocr"
PROMPT_VERSION = "1.1"
SERVICE_VERSION = f"media_analysis.transcribe_ocr.2+gemini.{GEMINI_SERVICE_VERSION}"


def build_transcribe_and_ocr_graph_node(
    deps: CampaignGraphDeps,
    *,
    service: GeminiMediaAnalysisService | None = None,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def node(state: CampaignGenerationState) -> dict[str, Any]:
        short = focus_short(state)
        generation_input = state.get("generation_input")
        inspection = (state.get("node_outputs") or {}).get("N02") or {}
        inspected = inspection.get("status") == "completed"
        prompt = deps.prompts.load(PROMPT_ID, PROMPT_VERSION)
        model = service.model if service else media_model_for(deps)
        asset = find_asset_by_storage_key(deps, short.storage_key) if short else None
        checksum = inspection.get("checksum") or (asset.checksum if asset else None)
        input_hash = canonical_hash(
            {
                "node": NODE_ID,
                "service_version": SERVICE_VERSION,
                "model": model,
                "prompt_hash": prompt.content_hash,
                "short_id": str(short.source_short_id) if short else None,
                "checksum": checksum,
            }
        )
        attempt = deps.persistence.begin_attempt(
            run=deps.run,
            node_id=NODE_ID,
            input_hash=input_hash,
            input_artifact_ids=upstream_artifact_ids(state, "N02"),
            service_version=SERVICE_VERSION,
        )
        if short is None:
            return save_unavailable(deps, attempt, NODE_ID, "no_source_media")
        source = {
            "source_short_id": str(short.source_short_id),
            "source_asset_id": str(asset.id) if asset else None,
            "checksum": checksum,
        }
        analyzer = service or build_media_service(deps)
        if analyzer is None:
            return save_unavailable(
                deps, attempt, NODE_ID, "provider_unavailable", **source
            )
        try:
            path = await ensure_local_source(deps, short)
            duration_ms = inspection.get("duration_ms") if inspected else None
            context = {
                "duration_ms": duration_ms,
                "width": inspection.get("width") if inspected else None,
                "height": inspection.get("height") if inspected else None,
                "has_audio": inspection.get("has_audio") if inspected else None,
                "expected_source_language": (
                    generation_input.source_language_code if generation_input else None
                ),
                "scene_timestamps_ms": (
                    inspection.get("representative_timestamps_ms", [])[:60]
                    if inspected
                    else []
                ),
            }
            result = await analyzer.analyze_video(
                video_path=path,
                instructions=prompt.content,
                context="Context JSON:\n" + json.dumps(context, ensure_ascii=False),
                response_model=WireTranscriptOcr,
            )
            normalized = normalize_transcript_ocr(
                result.output, duration_ms=duration_ms
            )
            core = normalized.core
            payload: dict[str, Any] = {
                "status": "completed",
                **source,
                **core.model_dump(mode="json"),
                "speech_segments": [
                    s.model_dump(mode="json") for s in normalized.speech_segments
                ],
                "speech_present": normalized.speech_present,
                "music_present": normalized.music_present,
                "speech_kinds": normalized.speech_kinds,
                "lyrics_present": normalized.lyrics_present,
                "ocr_box_format": OCR_BOX_FORMAT,
                "low_confidence_threshold": LOW_CONFIDENCE_THRESHOLD,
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
                warnings=list(core.warnings),
                provider=result.provider,
                model_version=result.model_version,
                prompt_id=f"{prompt.prompt_id}@v{prompt.version}",
                prompt_hash=prompt.content_hash,
                usage=result.usage.as_dict(),
            )
        except (MediaAnalysisError, AppError) as exc:
            logger.warning("n03_transcribe_ocr_failed code=%s", exc.code)
            return save_failure(
                deps,
                attempt,
                NODE_ID,
                code=exc.code,
                message=f"Transcription/OCR failed: {exc}",
                **source,
            )
        except Exception:
            logger.exception("n03_transcribe_ocr_error")
            return save_failure(
                deps,
                attempt,
                NODE_ID,
                code="transcribe_ocr_error",
                message="Transcription/OCR failed unexpectedly.",
                **source,
            )

    return node
