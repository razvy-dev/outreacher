"""N04 analyze_source_strategy graph node (thin orchestration)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    read_source_media,
    read_source_text,
)
from app.infrastructure.workflows.campaign_generation.creative.llm import (
    CreativeLLM,
    load_prompt,
)
from app.infrastructure.workflows.campaign_generation.creative.source_strategy_service import (
    run_source_strategy,
)
from app.infrastructure.workflows.campaign_generation.creative.support import (
    NodeRecorder,
    input_artifact_ids,
    node_update,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

NODE_ID = "N04"
SCHEMA_VERSION = "n04-source-strategy-v1"


def build_analyze_source_strategy_graph_node(
    deps: CampaignGraphDeps,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def analyze_source_strategy_node(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        recorder = NodeRecorder(deps, node_id=NODE_ID, schema_version=SCHEMA_VERSION)
        llm: CreativeLLM | None = None
        try:
            generation_input = state["generation_input"]
            media = read_source_media(state)
            text = read_source_text(state)
            prompt = load_prompt(
                deps, node_code="n04", capability="analyze_source_strategy"
            )
            llm = CreativeLLM(deps, prompt=prompt)
            recorder.begin(
                {
                    "copy_hash": generation_input.original_text,
                    "objective": generation_input.objective,
                    "n02": state.get("node_outputs", {}).get("N02"),
                    "n03": state.get("node_outputs", {}).get("N03"),
                    "prompt_hash": prompt.content_hash,
                    "model": deps.ai_model,
                },
                input_artifact_ids(state, ["N01", "N02", "N03"]),
            )
            if (
                not generation_input.original_text.strip()
                and not text.speech
                and media is None
            ):
                return recorder.unavailable(
                    "no_source_signals",
                    "Source copy, transcript and scene analysis are all missing.",
                )
            analysis, catalog = await run_source_strategy(
                llm, generation_input=generation_input, media=media, text=text
            )
            warnings = list(analysis.warnings)
            if not text.available:
                warnings.append(
                    "N03 transcript/OCR unavailable; analysis uses copy and scenes only."
                )
            if media is None:
                warnings.append(
                    "N02 scene analysis unavailable; no scene evidence was cited."
                )
            visual_missing = sum(
                item.status == "missing" for item in text.visual_coverage
            )
            visual_low = sum(
                item.status == "low_confidence" for item in text.visual_coverage
            )
            if visual_missing:
                warnings.append(
                    f"Visual scene evidence is missing for {visual_missing} source scene(s); those scenes were not described."
                )
            if visual_low:
                warnings.append(
                    f"Visual scene evidence is low-confidence for {visual_low} source scene(s)."
                )
            payload: dict[str, Any] = {
                "status": "ready",
                "source_strategy": analysis.model_dump(mode="json"),
                "evidence_catalog": catalog,
                "input_coverage": {
                    "copy": bool(generation_input.original_text.strip()),
                    "transcript_segments": len(text.speech),
                    "on_screen_text_items": len(text.on_screen),
                    "scenes": len(media.scenes) if media else 0,
                    "visual_scene_observations": len(text.visual_observations),
                    "visual_scene_missing": visual_missing,
                    "visual_scene_low_confidence": visual_low,
                },
                "source_language_code": generation_input.source_language_code,
                "detected_spoken_language": text.detected_language,
                "performance_note": analysis.performance_note,
                "warnings": warnings[:50],
            }
            evidence = [
                {"kind": "source", "reference_id": item["evidence_id"]}
                for item in catalog[:200]
            ]
            artifact = recorder.save(
                payload, llm=llm, warnings=warnings, evidence=evidence
            )
            return node_update(NODE_ID, artifact, payload)
        except Exception as exc:
            return recorder.fail(exc, llm=llm)

    return analyze_source_strategy_node
