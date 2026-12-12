"""N04 service: source copy + transcript + on-screen text + scenes -> SourceStrategyAnalysis."""

from __future__ import annotations

from typing import Any

from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    SourceMedia,
    SourceText,
)
from app.infrastructure.workflows.campaign_generation.creative.llm import CreativeLLM
from app.infrastructure.workflows.campaign_generation.nodes.analyze_source_strategy import (
    SourceStrategyAnalysis,
    SourceStrategyInput,
    analyze_source_strategy,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
)

_TASK = "Follow the Task section of the system prompt for this input."


def build_source_input(
    generation_input: CountryGenerationInput,
    media: SourceMedia | None,
    text: SourceText,
) -> SourceStrategyInput:
    scenes = [
        {
            "evidence_id": scene.scene_id,
            "start_ms": scene.source_start_ms,
            "end_ms": scene.source_end_ms,
        }
        for scene in (media.scenes if media else [])
    ]
    return SourceStrategyInput(
        original_copy=generation_input.original_text[:20000],
        supplied_objective=(generation_input.objective or "unspecified")[:128],
        transcript=[dict(item) for item in text.speech],
        on_screen_text=[
            {k: v for k, v in item.items() if k != "box"} for item in text.on_screen
        ],
        scene_candidates=scenes,
    )


def evidence_catalog(source: SourceStrategyInput) -> list[dict[str, Any]]:
    catalog: list[dict[str, Any]] = []
    if source.original_copy.strip():
        catalog.append({"evidence_id": "copy", "source": "copy"})
    for kind, items in (
        ("transcript", source.transcript),
        ("on_screen_text", source.on_screen_text),
        ("scene", source.scene_candidates),
    ):
        catalog.extend(
            {
                "evidence_id": item["evidence_id"],
                "source": kind,
                "start_ms": item["start_ms"],
                "end_ms": item["end_ms"],
            }
            for item in items
        )
    return catalog


class LLMSourceStrategyAnalyzer:
    """Implements Alex's ``SourceStrategyService`` on the shared AI client."""

    def __init__(self, llm: CreativeLLM, *, extra_context: dict[str, Any]) -> None:
        self.llm = llm
        self.extra_context = extra_context

    async def analyze_source_strategy(
        self, source: SourceStrategyInput
    ) -> SourceStrategyAnalysis:
        context = {
            **self.extra_context,
            "original_copy": source.original_copy,
            "supplied_objective": source.supplied_objective,
            "transcript": source.transcript,
            "on_screen_text": source.on_screen_text,
            "scene_candidates": source.scene_candidates,
            "evidence_catalog": evidence_catalog(source),
        }
        return await self.llm.generate(
            task=_TASK, context=context, response_model=SourceStrategyAnalysis
        )


def _span_issues(
    analysis: SourceStrategyAnalysis, catalog: list[dict[str, Any]]
) -> list[str]:
    known = {item["evidence_id"]: item for item in catalog}
    unknown: set[str] = set()
    spans = [*analysis.objective_evidence]
    for observation in analysis.observations:
        spans.extend(observation.evidence)
    for span in spans:
        if span.evidence_id not in known:
            unknown.add(span.evidence_id)
    if not unknown:
        return []
    return [
        "Analysis cites evidence ids outside the source catalog: "
        + ", ".join(sorted(unknown)[:10])
    ]


async def run_source_strategy(
    llm: CreativeLLM,
    *,
    generation_input: CountryGenerationInput,
    media: SourceMedia | None,
    text: SourceText,
) -> tuple[SourceStrategyAnalysis, list[dict[str, Any]]]:
    source = build_source_input(generation_input, media, text)
    catalog = evidence_catalog(source)
    analyzer = LLMSourceStrategyAnalyzer(
        llm,
        extra_context={
            "source_country": generation_input.source_country_name,
            "source_language": generation_input.source_language_name,
            "product_context": generation_input.product_context[:30],
            "detected_spoken_language": text.detected_language,
        },
    )
    analysis = await analyze_source_strategy(source, analyzer=analyzer)
    issues = _span_issues(analysis, catalog)
    analysis = analysis.model_copy(
        update={
            "warnings": [*analysis.warnings, *issues][:50],
            # Never let the provider rewrite the measured-performance disclaimer.
            "performance_note": SourceStrategyAnalysis.model_fields[
                "performance_note"
            ].default,
        }
    )
    return analysis, catalog
