"""Smoke-run the creative graph slice N04 -> N14 -> N15 -> N17 -> N18.

Uses an in-memory fake persistence (no DB rows) and one of two fixtures:

* ``builtin`` - hand-written upstream payloads (N01/N02/N03/N11/N12) for a
  Romanian-source Beach, Please! reel (24 s, OCR boxes); target bg by default.
* ``reel01`` - real N02/N03/N12 payloads captured for Short "Reel 01"
  (English source, 42.6 s, persistent POV caption naming an artist, artist
  poster at the end; N12 insufficient_evidence approved at N13), stored in
  ``scripts/fixtures/creative-reel01-en-v1.json`` (no Gemini call needed).
* ``--acceptance`` - five sanitized visual/copy/timing fixtures: silent product
  demo, spoken ad with OCR, missing/low-confidence visual evidence, short video
  with a long target-language script, and an immutable qualified claim.

``--live`` calls the configured chat provider (settings.AI_PROVIDER/AI_MODEL with
AI_MODEL_FALLBACKS); without it the script only validates the fixture contracts.

    docker compose exec -T backend sh -c \
      'cd /app && uv run python scripts/smoke_creative_nodes.py --live \
         --fixture reel01 --target-language ro
    uv run python scripts/smoke_creative_nodes.py --acceptance \
      --export-artifacts /tmp/creative-baseline
    uv run python scripts/smoke_creative_nodes.py --compare-artifacts \
      /tmp/creative-baseline/silent-product-demo /tmp/creative-candidate/silent-product-demo
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import difflib
import json
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from app.core.config import settings
from app.infrastructure.ai.messages import ChatResult, Usage, build_client
from app.infrastructure.ai.messages.fallback import (
    FallbackAIClient,
    configured_fallback_models,
)
from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService
from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
    canonical_hash,
)
from app.infrastructure.workflows.campaign_generation.creative import (
    build_analyze_source_strategy_graph_node,
    build_draft_localized_copy_graph_node,
    build_evaluate_draft_graph_node,
    build_plan_video_edit_graph_node,
    build_revise_draft_once_graph_node,
)
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowRun,
    WorkflowStatus,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
)
from app.infrastructure.workflows.campaign_generation.state import merge_node_maps
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    CountryShortInput,
    LocalizedCampaignDraft,
    LocalizedShortDraft,
)
from app.modules.campaign_internationalization.models import (
    CampaignCountryGenerationStatus,
)


def out(line: str = "") -> None:
    sys.stdout.write(line + "\n")


class FakePersistence:
    """In-memory stand-in for WorkflowPersistence (attempt/artifact bookkeeping only)."""

    def __init__(self) -> None:
        self.attempts: list[Any] = []
        self.artifacts: list[Any] = []

    def begin_attempt(
        self,
        *,
        run: Any,
        node_id: str,
        input_hash: str,
        input_artifact_ids: Any = None,
        service_version: str = "1",
    ) -> Any:
        attempt = SimpleNamespace(
            id=uuid.uuid4(),
            node_id=node_id,
            input_hash=input_hash,
            status="running",
            provider=None,
            model_version=None,
            prompt_id=None,
            prompt_hash=None,
            usage={},
            error=None,
        )
        self.attempts.append(attempt)
        return attempt

    def save_artifact(
        self,
        *,
        run: Any,
        attempt: Any,
        payload: dict[str, Any],
        schema_version: str,
        **kw: Any,
    ) -> Any:
        json.dumps(payload)  # must be JSON-serializable exactly like the JSON column
        artifact = SimpleNamespace(
            id=uuid.uuid4(),
            node_id=attempt.node_id,
            schema_version=schema_version,
            payload=payload,
            output_hash=canonical_hash(payload),
            **kw,
        )
        attempt.status = "succeeded"
        attempt.usage = kw.get("usage") or {}
        attempt.prompt_id = kw.get("prompt_id")
        self.artifacts.append(artifact)
        return artifact

    def fail_attempt(self, attempt: Any, *, code: str, message: str) -> None:
        attempt.status = "failed"
        attempt.error = {"code": code, "message": message}


_CANNED: dict[str, dict[str, Any]] = {
    "SourceStrategyAnalysis": {
        "objective": "ticket_sales",
        "objective_provenance": "supplied",
        "objective_evidence": [
            {"evidence_id": "copy", "source": "copy", "quote": "Ia-ti abonamentul acum"}
        ],
        "observations": [
            {
                "field": "hook",
                "value": "Crowd call-out opening",
                "provenance": "inferred",
                "confidence": "medium",
                "evidence": [
                    {
                        "evidence_id": "tr-1",
                        "source": "transcript",
                        "start_ms": 300,
                        "end_ms": 2100,
                    }
                ],
            }
        ],
    },
    "LocalizedCopyResponse": {
        "headline": "Най-голямото трап парти е на една граница разстояние",
        "primary_text": "Beach, Please! 2027 - 9-12 юли, Костинещи. Early Bird: 549 RON (~110 EUR) до 31 януари.",
        "call_to_action": "Вземи Early Bird пропуск на beachplease.ro",
        "on_screen_hook": "Лятото ти е на една граница",
        "caption_lines": [
            "Лятото ти е на една граница",
            "9-12 юли, Костинещи",
            "Early Bird ~110 EUR",
        ],
        "short_title": "Beach, Please! 2027 - Early Bird (BG)",
        "voiceover_text": "Готови ли сте? Beach, Please! се връща през юли.",
        "rationale": "Travel framing and EUR price for Bulgarian fans.",
        "evidence_ids": ["ev-bg-travel-1", "made-up-id"],
    },
    "TextLocalizationResponse": {
        "items": [
            {
                "evidence_id": "ocr-1",
                "action": "change",
                "kind": "message",
                "text": "POV: e iulie 2027 și Ken Carson face show pe scena Beach, Please!",
            },
            {"evidence_id": "ocr-2", "action": "keep", "kind": "logo"},
            {
                "evidence_id": "ocr-3",
                "action": "change",
                "kind": "message",
                "text": "ANUNȚ OFICIAL ARTIST",
            },
            {"evidence_id": "ocr-4", "action": "keep", "kind": "artist_name"},
            {
                "evidence_id": "ocr-5",
                "action": "change",
                "kind": "message",
                "text": "IA-ȚI BILETUL ACUM BEACH-PLEASE.RO",
            },
        ],
        "rationale": "Fake: localize message text, keep logo and artist name.",
    },
    "EditBriefResponse": {
        "sequence": [
            {
                "scene_id": "scene-3",
                "caption_text": "Лятото ти е на една граница",
                "rationale": "Crowd energy first.",
            },
            {"scene_id": "scene-1", "rationale": "Brand reveal."},
            {
                "scene_id": "scene-2",
                "caption_text": "9-12 юли, Костинещи",
                "rationale": "Replace RO date text.",
            },
            {
                "scene_id": "scene-5",
                "caption_text": "Early Bird ~110 EUR",
                "source_in_ms": 15000,
                "source_out_ms": 19000,
                "rationale": "Price.",
            },
        ],
        "end_card_scene_id": "scene-6",
        "end_card_text": "Вземи пропуск на beachplease.ro",
        "non_translation_changes": ["Opens on crowd energy instead of the logo card"],
        "rationale": "Hook-first ordering for a less-aware market.",
    },
    "DraftEvaluationResponse": {
        "rubric": [
            {
                "dimension": d,
                "score": 1 if d == "cultural_fit" else 2,
                "reason": "ok",
                "fixes": ["Mention Varna"] if d == "cultural_fit" else [],
            }
            for d in [
                "objective_alignment",
                "audience_relevance",
                "cultural_fit",
                "persuasive_clarity",
                "differentiation",
                "brand_fidelity",
                "evidence_support",
            ]
        ],
        "issues": [],
    },
}


def canned_response(model_name: str, fixture_name: str) -> dict[str, Any]:
    """Deterministic dry-run provider output, tailored only where a fixture needs it."""
    if model_name == "VoiceoverShorteningResponse":
        if fixture_name == "long-script-short-video":
            return {
                "voiceover_text": (
                    "Early Bird 549 RON 110 EUR bis 31. Januar auf beachplease.ro. "
                    "Dieser Text bleibt absichtlich zu lang, damit die deterministische "
                    "Budgetlogik ihn an einer Satzgrenze kuerzen muss."
                ),
                "warnings": ["fake provider did not shorten enough"],
            }
        return {
            "voiceover_text": (
                "Early Bird 549 RON 110 EUR until 31 January at beachplease.ro. "
                "This deliberately remains too long so the deterministic budget "
                "fallback must cut it at a sentence boundary."
            ),
            "warnings": ["fake provider did not shorten enough"],
        }
    data = copy.deepcopy(_CANNED[model_name])
    if model_name == "SourceStrategyAnalysis" and fixture_name == "silent-product-demo":
        data["objective"] = "product_sales"
        data["objective_evidence"] = [
            {"evidence_id": "copy", "source": "copy", "quote": "leakproof bottle"}
        ]
        data["observations"] = [
            {
                "field": "hook",
                "value": "A silent visible demonstration shows the bottle cap being closed and the bottle inverted without spills.",
                "provenance": "inferred",
                "confidence": "high",
                "evidence": [
                    {
                        "evidence_id": "vis-scene-2",
                        "source": "visual_scene",
                        "start_ms": 4000,
                        "end_ms": 8000,
                    }
                ],
            },
            {
                "field": "conversion_mechanism",
                "value": "The demonstration supports a product purchase offer without relying on speech or OCR.",
                "provenance": "inferred",
                "confidence": "medium",
                "evidence": [
                    {
                        "evidence_id": "vis-scene-3",
                        "source": "visual_scene",
                        "start_ms": 8000,
                        "end_ms": 12000,
                    }
                ],
            },
        ]
    if model_name == "LocalizedCopyResponse":
        if fixture_name in {"silent-product-demo", "qualified-claim"}:
            data.update(
                {
                    "headline": "A leakproof bottle, proven without a word",
                    "primary_text": (
                        "The bottle is leakproof when the cap is fully closed. "
                        "Watch the cap close, the bottle invert, and water stay inside. "
                        "Launch offer: 29 USD until 31 January at example.com/shop."
                    ),
                    "call_to_action": "Buy the 29 USD launch offer at example.com/shop",
                    "on_screen_hook": "Leakproof when fully closed",
                    "caption_lines": [
                        "Leakproof when fully closed",
                        "See the visible cap test",
                        "29 USD until 31 January",
                    ],
                    "short_title": "Leakproof bottle demo - launch offer",
                    "voiceover_text": (
                        "Watch the cap close and the bottle invert. It is leakproof "
                        "when the cap is fully closed. The 29 USD launch offer ends "
                        "31 January at example.com/shop."
                    ),
                    "rationale": "The silent visual demonstration is the evidence for the hook.",
                    "evidence_ids": ["vis-scene-1", "vis-scene-2", "vis-scene-3"],
                    "claim_refs": (
                        ["claim-leakproof"]
                        if fixture_name == "qualified-claim"
                        else []
                    ),
                }
            )
        elif fixture_name == "long-script-short-video":
            long_tail = " ".join(
                f"Satz {index} ergaenzt weitere Details zum Strandurlaub, den Tickets und den Sommerplan."
                for index in range(1, 12)
            )
            data.update(
                {
                    "headline": "Der Sommer ist nur eine Grenze entfernt",
                    "primary_text": "Beach, Please! 2027: 9.-12. Juli in Costinesti. Early Bird 549 RON (~110 EUR) bis 31. Januar, Tickets auf beachplease.ro.",
                    "call_to_action": "Early-Bird-Ticket auf beachplease.ro sichern",
                    "on_screen_hook": "Dein Sommer ist nah",
                    "caption_lines": [
                        "Dein Sommer ist nah",
                        "9.-12. Juli, Costinesti",
                        "Early Bird ~110 EUR",
                    ],
                    "short_title": "Beach, Please! 2027 - Early Bird (DE)",
                    "rationale": "Short target video needs a compact localized script.",
                }
            )
            data["voiceover_text"] = (
                "Early Bird 549 RON 110 EUR bis 31. Januar auf beachplease.ro. "
                + long_tail
            )
    if model_name == "EditBriefResponse":
        if fixture_name in {"silent-product-demo", "qualified-claim"}:
            data["sequence"] = [
                {
                    "scene_id": "scene-2",
                    "caption_text": "Leakproof when fully closed",
                    "evidence_ids": ["vis-scene-2"],
                    "rationale": "The cap-close and inversion demonstration is the strongest observable proof.",
                },
                {
                    "scene_id": "scene-1",
                    "caption_text": "See the visible cap test",
                    "evidence_ids": ["vis-scene-1"],
                    "rationale": "The product is visibly rotated and inspected before the demonstration.",
                },
                {
                    "scene_id": "scene-3",
                    "caption_text": "29 USD until 31 January",
                    "evidence_ids": ["vis-scene-3"],
                    "rationale": "The closing use shot supports the offer end card.",
                },
            ]
            data["end_card_scene_id"] = "scene-3"
            data["end_card_text"] = "Buy at example.com/shop"
            data["rationale"] = "Visual demonstration first because the source has no speech or OCR."
        elif fixture_name == "long-script-short-video":
            data["sequence"] = [
                {
                    "scene_id": "scene-1",
                    "caption_text": "Dein Sommer ist nah",
                    "evidence_ids": ["vis-scene-1"],
                    "rationale": "Short hook scene first.",
                },
                {
                    "scene_id": "scene-2",
                    "caption_text": "Early Bird ~110 EUR",
                    "evidence_ids": ["vis-scene-2"],
                    "rationale": "Closing offer scene is visually observed.",
                },
            ]
            data["end_card_scene_id"] = "scene-2"
    return data


class FakeAI:
    """Dry-run provider: returns canned structured output per response model."""

    def __init__(self, fixture_name: str = "builtin") -> None:
        self.fixture_name = fixture_name

    async def chat(
        self,
        messages: Any,
        *,
        config: Any,
        system: Any = None,
        tools: Any = None,
        response_model: Any = None,
        expect_json: bool = False,
    ) -> ChatResult:
        return ChatResult(
            parsed=canned_response(response_model.__name__, self.fixture_name),
            usage=Usage(input_tokens=1, output_tokens=1),
        )

    async def aclose(self) -> None:
        return None


@dataclass
class SmokeRunResult:
    exit_code: int
    state: dict[str, Any]
    persistence: FakePersistence
    inputs: dict[str, dict[str, Any]]
    run_id: uuid.UUID


TARGETS: dict[str, tuple[str, str, str]] = {
    "bg": ("BG", "Bulgaria", "Bulgarian"),
    "ro": ("RO", "Romania", "Romanian"),
    "de": ("DE", "Germany", "German"),
    "en": ("US", "United States", "English"),
}
REEL01_FIXTURE = Path(__file__).parent / "fixtures" / "creative-reel01-en-v1.json"


def reel01_fixture(
    target: str,
) -> tuple[CountryGenerationInput, dict[str, dict[str, Any]], dict[str, uuid.UUID]]:
    data = json.loads(REEL01_FIXTURE.read_text(encoding="utf-8"))
    source = data["source"]
    org, campaign, generation = (uuid.uuid4() for _ in range(3))
    short_id = uuid.UUID(source["short_id"])
    country_code, country_name, language_name = TARGETS[target]
    generation_input = CountryGenerationInput(
        campaign_id=campaign,
        organization_id=org,
        organization_owner_id=uuid.uuid4(),
        original_text=source["original_text"],
        source_country_name=source["source_country_name"],
        source_country_code=source["source_country_code"],
        source_language_name=source["source_language_name"],
        source_language_code=source["source_language_code"],
        objective=source["objective"],
        product_context=source["product_context"],
        target_country_code=country_code,
        target_country_name=country_name,
        target_language_code=target,
        target_language_name=language_name,
        shorts=[
            CountryShortInput(
                source_short_id=short_id,
                name=source["short_name"],
                date=datetime(2026, 12, 12, tzinfo=UTC),
                transcript=None,
                storage_key=source["storage_key"],
                generation_id=generation,
                status=CampaignCountryGenerationStatus.PENDING,
            )
        ],
        generation_id=generation,
        focus_short_id=short_id,
    )
    ids = {node: uuid.uuid4() for node in ("N01", "N02", "N03", "N11", "N12", "N13")}
    outputs: dict[str, dict[str, Any]] = {
        "N01": {"status": "ready", "schema_version": "1", "asset_count": 1},
        "N02": data["N02"],
        "N03": data["N03"],
        "N11": data["N11"],
        "N12": data["N12"],
        # N12 is insufficient_evidence: a human approved that exact artifact.
        "N13": {"decision": "approved", "artifact_id": str(ids["N12"])},
    }
    return generation_input, outputs, ids


def fixture(
    target: str = "bg",
) -> tuple[CountryGenerationInput, dict[str, dict[str, Any]], dict[str, uuid.UUID]]:
    org, campaign, generation, short_id = (uuid.uuid4() for _ in range(4))
    asset_id = uuid.uuid4()
    generation_input = CountryGenerationInput(
        campaign_id=campaign,
        organization_id=org,
        organization_owner_id=uuid.uuid4(),
        original_text=(
            "Beach, Please! 2027 revine pe plaja din Costinesti, 9-12 iulie! Patru zile de "
            "trap, hip-hop si party pe nisip, cu artisti internationali si cele mai mari nume "
            "din Romania. Abonamentele Early Bird sunt disponibile acum la 549 lei - pretul "
            "creste la 1 februarie. Ia-ti abonamentul acum pe beachplease.ro!"
        ),
        source_country_name="Romania",
        source_country_code="RO",
        source_language_name="Romanian",
        source_language_code="ro",
        objective="ticket_sales",
        product_context=[
            "Beach, Please! Festival 2027, Costinesti beach, Romania, 9-12 July 2027.",
            "4-day general access pass, Early Bird tier: 549 RON (approx. 110 EUR) until 31 January 2027.",
            "Camping on site available; shuttle buses from Bucharest and Constanta.",
            "Lineup: international trap and hip-hop headliners plus Romanian artists (full lineup TBA).",
        ],
        target_country_code=TARGETS[target][0],
        target_country_name=TARGETS[target][1],
        target_language_code=target,
        target_language_name=TARGETS[target][2],
        shorts=[
            CountryShortInput(
                source_short_id=short_id,
                name="Beach, Please! 2027 - Early Bird reel",
                date=datetime(2026, 11, 20, tzinfo=UTC),
                transcript=None,
                storage_key="private/demo/beach-please-reel.mp4",
                generation_id=generation,
                status=CampaignCountryGenerationStatus.PENDING,
            )
        ],
        generation_id=generation,
        focus_short_id=short_id,
    )
    scenes = [
        (0, 2400),
        (2400, 6100),
        (6100, 10200),
        (10200, 14800),
        (14800, 19600),
        (19600, 24000),
    ]
    outputs: dict[str, dict[str, Any]] = {
        "N01": {
            "status": "ready",
            "schema_version": "1",
            "product_count": 1,
            "asset_count": 1,
        },
        "N02": {
            "status": "ready",
            "source_asset_id": str(asset_id),
            "duration_ms": 24000,
            "width": 1080,
            "height": 1920,
            "scene_candidates": [
                {
                    "scene_id": f"scene-{index}",
                    "start_ms": a,
                    "end_ms": b,
                    "representative_frame_ms": (a + b) // 2,
                    "score": 0.6,
                }
                for index, (a, b) in enumerate(scenes, start=1)
            ],
        },
        "N03": {
            "status": "ready",
            "detected_language": "ro",
            "speech_segments": [
                {
                    "text": "Costinesti, sunteti gata?",
                    "start_ms": 300,
                    "end_ms": 2100,
                    "language": "ro",
                    "confidence": 0.93,
                },
                {
                    "text": "Beach, Please! se intoarce in iulie, patru zile pe plaja.",
                    "start_ms": 2600,
                    "end_ms": 5900,
                    "language": "ro",
                    "confidence": 0.9,
                },
                {
                    "text": "Cei mai tari artisti de trap si hip-hop, direct pe nisip.",
                    "start_ms": 6300,
                    "end_ms": 9800,
                    "language": "ro",
                    "confidence": 0.88,
                },
                {
                    "text": "Abonamentele Early Bird sunt acum doar 549 de lei.",
                    "start_ms": 15000,
                    "end_ms": 18900,
                    "language": "ro",
                    "confidence": 0.91,
                },
                {
                    "text": "Ne vedem pe plaja!",
                    "start_ms": 20000,
                    "end_ms": 21800,
                    "language": "ro",
                    "confidence": 0.95,
                },
            ],
            "on_screen_text": [
                {
                    "text": "BEACH, PLEASE! 2027",
                    "start_ms": 0,
                    "end_ms": 2400,
                    "box": {"x": 0.12, "y": 0.18, "width": 0.76, "height": 0.1},
                },
                {
                    "text": "9-12 IULIE - COSTINESTI",
                    "start_ms": 2400,
                    "end_ms": 6100,
                    "box": {"x": 0.15, "y": 0.62, "width": 0.7, "height": 0.07},
                },
                {
                    "text": "EARLY BIRD 549 LEI",
                    "start_ms": 14800,
                    "end_ms": 19600,
                    "box": {"x": 0.18, "y": 0.45, "width": 0.64, "height": 0.09},
                },
            ],
        },
        "N11": {
            "status": "unverified",
            "platform": "instagram",
            "placement": "reels",
            "constraints": [],
            "rule_set_version": None,
            "aspect_ratio": 0.5625,
            "min_duration_ms": 3000,
            "max_duration_ms": 90000,
            "warnings": ["Official safe-zone guidance could not be verified."],
        },
        "N12": {
            "status": "ready",
            "audience": "Bulgarian Gen Z and young adults (18-27) who follow trap/hip-hop and already travel to the Romanian seaside or Varna/Sunny Beach in summer.",
            "positioning": "The biggest trap and hip-hop beach festival in the region, a short trip across the border from Varna and Ruse.",
            "hook": "Your summer's biggest party is one border away: four days of trap on the beach in Costinesti.",
            "problem": "Bulgarian fans rarely get headliner trap/hip-hop festivals at home and plan summer trips with friends early.",
            "benefit": "Four days of headliners, beach and camping with friends for one Early Bird price.",
            "proof": [
                "Festival dates 9-12 July 2027 in Costinesti",
                "Early Bird pass 549 RON (approx. 110 EUR)",
            ],
            "objections": [
                "Travel distance and border crossing",
                "Price in a foreign currency",
            ],
            "approved_offer_cta": "Early Bird 4-day pass: 549 RON (approx. 110 EUR) until 31 January - buy at beachplease.ro",
            "brand_constraints": [
                "Keep the name 'Beach, Please!' untranslated",
                "Do not promise specific artists (lineup TBA)",
            ],
            "scene_instructions": [
                "Open on the crowd/beach energy shot, not the logo card",
                "Show dates and location clearly with travel framing from Bulgaria",
                "Close with the Early Bird price in EUR as well as RON",
            ],
            "material_change_rationale": "Bulgarian audience needs travel framing (distance from Varna) and a EUR price reference; logo-first opening is weaker for a less-aware market.",
            "evidence_ids": ["ev-bg-travel-1", "ev-bg-genz-2", "ev-price-3"],
            "contradictions": [],
            "unresolved_claims": [],
            "warnings": [],
        },
    }
    ids = {node: uuid.uuid4() for node in ("N01", "N02", "N03", "N11", "N12")}
    return generation_input, outputs, ids


def _visual_observation(
    scene_id: str,
    start_ms: int,
    end_ms: int,
    *,
    actions: list[str],
    products: list[dict[str, Any]] | None = None,
    demonstrations: list[str] | None = None,
    context: list[str] | None = None,
    confidence: float = 0.88,
    missing_reason: str | None = None,
) -> dict[str, Any]:
    return {
        "evidence_id": f"vis-{scene_id}",
        "scene_id": scene_id,
        "start_ms": start_ms,
        "end_ms": end_ms,
        "content_kind": "observable",
        "observable_actions": actions,
        "visible_products": products or [],
        "demonstrations": demonstrations or [],
        "salient_visual_context": context or [],
        "confidence": confidence,
        "missing_reason": missing_reason,
    }


def _visual_coverage(
    outputs: dict[str, dict[str, Any]],
    observations: list[dict[str, Any]],
    *,
    missing: dict[str, str] | None = None,
    low: set[str] | None = None,
) -> list[dict[str, Any]]:
    missing = missing or {}
    low = low or set()
    by_scene = {item["scene_id"]: item for item in observations}
    rows: list[dict[str, Any]] = []
    for scene in outputs["N02"]["scene_candidates"]:
        scene_id = scene["scene_id"]
        observation = by_scene.get(scene_id)
        if scene_id in missing or observation is None:
            rows.append(
                {
                    "scene_id": scene_id,
                    "start_ms": scene["start_ms"],
                    "end_ms": scene["end_ms"],
                    "status": "missing",
                    "evidence_id": None,
                    "reason": missing.get(
                        scene_id, "No validated visual observation was returned."
                    ),
                }
            )
        elif scene_id in low or float(observation["confidence"]) < 0.65:
            rows.append(
                {
                    "scene_id": scene_id,
                    "start_ms": scene["start_ms"],
                    "end_ms": scene["end_ms"],
                    "status": "low_confidence",
                    "evidence_id": observation["evidence_id"],
                    "reason": observation.get("missing_reason")
                    or "Visual observation confidence is below the review threshold.",
                }
            )
        else:
            rows.append(
                {
                    "scene_id": scene_id,
                    "start_ms": scene["start_ms"],
                    "end_ms": scene["end_ms"],
                    "status": "observed",
                    "evidence_id": observation["evidence_id"],
                    "reason": None,
                }
            )
    return rows


def _set_visual_evidence(
    outputs: dict[str, dict[str, Any]],
    observations: list[dict[str, Any]],
    *,
    missing: dict[str, str] | None = None,
    low: set[str] | None = None,
) -> None:
    coverage = _visual_coverage(outputs, observations, missing=missing, low=low)
    outputs["N03"]["visual_scene_observations"] = observations
    outputs["N03"]["visual_scene_coverage"] = coverage
    outputs["N03"]["visual_evidence_summary"] = {
        "scene_count": len(coverage),
        "observed": sum(row["status"] == "observed" for row in coverage),
        "low_confidence": sum(row["status"] == "low_confidence" for row in coverage),
        "missing": sum(row["status"] == "missing" for row in coverage),
        "dropped_items": 0,
    }


def _festival_visual_outputs(outputs: dict[str, dict[str, Any]]) -> None:
    scenes = {item["scene_id"]: item for item in outputs["N02"]["scene_candidates"]}

    def obs(
        scene_id: str, actions: list[str], context: list[str], confidence: float = 0.86
    ) -> dict[str, Any]:
        scene = scenes[scene_id]
        return _visual_observation(
            scene_id,
            scene["start_ms"],
            scene["end_ms"],
            actions=actions,
            context=context,
            confidence=confidence,
        )

    _set_visual_evidence(
        outputs,
        [
            obs(
                "scene-1",
                ["A festival wordmark card fills the frame"],
                ["static close-up graphic, no people visible"],
            ),
            obs(
                "scene-2",
                ["Crowd members move toward the stage on a beach"],
                ["wide daylight beach shot with a stage in the background"],
            ),
            obs(
                "scene-3",
                ["A crowd raises hands while music plays"],
                ["handheld crowd-level shot, bright daylight"],
            ),
            obs(
                "scene-4",
                ["People dance near the shoreline"],
                ["wide beach and water visible behind the crowd"],
            ),
            obs(
                "scene-5",
                ["A hand scrolls a ticket purchase page on a phone"],
                ["close-up phone screen; price text also appears as OCR"],
            ),
            obs(
                "scene-6",
                ["The festival wordmark and dates remain on a closing graphic"],
                ["static end graphic"],
            ),
        ],
    )


def _product_strategy(outputs: dict[str, dict[str, Any]]) -> None:
    outputs["N12"].update(
        {
            "audience": "Practical shoppers looking for a durable everyday bottle.",
            "positioning": "A simply demonstrated leakproof everyday bottle with a time-limited launch offer.",
            "hook": "Watch the bottle pass a visible leak test without a spoken sales pitch.",
            "problem": "Reusable bottles can leak inside bags when the cap is not secure.",
            "benefit": "A visible cap-close and inversion demonstration shows the leakproof use case.",
            "proof": ["Visible cap-close and inversion demonstration"],
            "objections": ["Leakproof performance depends on correct cap closure"],
            "approved_offer_cta": "Launch offer: 29 USD until 31 January at example.com/shop",
            "brand_constraints": [
                "Do not claim the bottle is leakproof when the cap is not fully closed",
                "Do not infer the demonstrator's age, gender identity or other sensitive attributes",
            ],
            "scene_instructions": [
                "Open on the cap-close or inversion demonstration",
                "Keep the qualifier 'when the cap is fully closed' with the leakproof claim",
            ],
            "evidence_ids": ["vis-scene-1", "vis-scene-2", "vis-scene-3"],
        }
    )


def _product_media_outputs(outputs: dict[str, dict[str, Any]]) -> None:
    outputs["N02"].update({"duration_ms": 12_000, "width": 1080, "height": 1920})
    outputs["N02"]["scene_candidates"] = [
        {
            "scene_id": f"scene-{index}",
            "start_ms": start,
            "end_ms": end,
            "representative_frame_ms": (start + end) // 2,
            "score": 0.6,
        }
        for index, (start, end) in enumerate([(0, 4000), (4000, 8000), (8000, 12000)], start=1)
    ]
    observations = [
        _visual_observation(
            "scene-1",
            0,
            4000,
            actions=["A hand rotates a steel bottle toward the camera"],
            products=[
                {
                    "description": "matte steel reusable bottle",
                    "brand_or_label": None,
                    "demonstration": None,
                    "confidence": 0.9,
                }
            ],
            context=["close-up tabletop shot in bright light"],
        ),
        _visual_observation(
            "scene-2",
            4000,
            8000,
            actions=[
                "A hand twists the cap closed",
                "The bottle is inverted over a dry cloth",
            ],
            products=[
                {
                    "description": "matte steel reusable bottle with screw cap",
                    "brand_or_label": None,
                    "demonstration": "cap is fully closed and the bottle is inverted",
                    "confidence": 0.92,
                }
            ],
            demonstrations=["no visible water escapes while the bottle remains inverted"],
            context=["close-up tabletop demonstration"],
            confidence=0.93,
        ),
        _visual_observation(
            "scene-3",
            8000,
            12_000,
            actions=["The bottle is placed upright beside a small price card"],
            products=[
                {
                    "description": "matte steel reusable bottle",
                    "brand_or_label": None,
                    "demonstration": None,
                    "confidence": 0.88,
                }
            ],
            context=["static tabletop closing shot"],
        ),
    ]
    _set_visual_evidence(outputs, observations)
    outputs["N03"].update(
        {
            "detected_language": None,
            "speech_segments": [],
            "transcript": [],
            "on_screen_text": [],
            "low_confidence_spans": [],
            "speech_present": False,
            "music_present": False,
            "warnings": ["No speech or on-screen text was detected."],
        }
    )


def acceptance_fixture(
    name: str,
) -> tuple[CountryGenerationInput, dict[str, dict[str, Any]], dict[str, uuid.UUID], str]:
    """One sanitized acceptance fixture and its default target language."""
    if name == "spoken-ad-ocr":
        generation_input, outputs, ids = fixture("bg")
        _festival_visual_outputs(outputs)
        outputs["N11"].update(
            {
                "status": "verified",
                "rule_set_version": "fixture-placement-v1",
                "constraints": [
                    {
                        "placement": "reels",
                        "safe_zone": {"x": 0.1, "y": 0.14, "width": 0.8, "height": 0.6},
                    }
                ],
                "warnings": [],
            }
        )
        return generation_input, outputs, ids, "bg"

    if name in {"silent-product-demo", "qualified-claim"}:
        generation_input, outputs, ids = fixture("en")
        generation_input = generation_input.model_copy(
            update={
                "original_text": (
                    "Meet the everyday leakproof bottle. The visible cap-close and "
                    "inversion test shows how it helps keep bags dry. Launch offer: "
                    "29 USD until 31 January at example.com/shop."
                ),
                "source_country_name": "United States",
                "source_country_code": "US",
                "source_language_name": "English",
                "source_language_code": "en",
                "objective": "product_sales",
                "product_context": [
                    "Reusable steel bottle",
                    "Leakproof when the cap is fully closed",
                    "Launch offer 29 USD until 31 January at example.com/shop",
                ],
            }
        )
        _product_media_outputs(outputs)
        _product_strategy(outputs)
        if name == "qualified-claim":
            outputs["N01"] = {
                **outputs["N01"],
                "immutable_campaign_context": {
                    "campaign_audience": "Practical shoppers looking for a durable everyday bottle.",
                    "offer_facts": {
                        "price": "29 USD",
                        "end_date": "31 January",
                        "landing_page": "example.com/shop",
                    },
                    "approved_claims": [
                        {
                            "id": "claim-leakproof",
                            "statement": "The bottle is leakproof",
                            "qualifier": "when the cap is fully closed",
                            "status": "approved",
                            "approval_version": "fixture-v1",
                        }
                    ],
                    "proof_records": [
                        {
                            "id": "proof-visual-inversion",
                            "summary": "Visible cap-close and inversion demonstration",
                            "evidence_id": "vis-scene-2",
                        }
                    ],
                    "brand_examples": [
                        {
                            "id": "brand-example-1",
                            "text": "Leakproof when fully closed. Proven visibly.",
                        }
                    ],
                },
            }
        return generation_input, outputs, ids, "en"

    if name == "visual-evidence-missing":
        generation_input, outputs, ids = fixture("bg")
        scenes = {item["scene_id"]: item for item in outputs["N02"]["scene_candidates"]}
        low_scene = scenes["scene-2"]
        observations = [
            _visual_observation(
                "scene-2",
                low_scene["start_ms"],
                low_scene["end_ms"],
                actions=["A crowd moves near a stage"],
                context=["dark wide shot; details are hard to verify"],
                confidence=0.42,
                missing_reason="scene too dark to verify product or detailed actions",
            )
        ]
        _set_visual_evidence(
            outputs,
            observations,
            missing={
                scene_id: "No validated visual observation was returned for this scene."
                for scene_id in scenes
                if scene_id != "scene-2"
            },
            low={"scene-2"},
        )
        return generation_input, outputs, ids, "bg"

    if name == "long-script-short-video":
        generation_input, outputs, ids = fixture("de")
        outputs["N02"]["duration_ms"] = 8_000
        outputs["N02"]["scene_candidates"] = [
            {
                "scene_id": f"scene-{index}",
                "start_ms": start,
                "end_ms": end,
                "representative_frame_ms": (start + end) // 2,
                "score": 0.6,
            }
            for index, (start, end) in enumerate([(0, 4000), (4000, 8000)], start=1)
        ]
        observations = [
            _visual_observation(
                "scene-1",
                0,
                4000,
                actions=["A crowd moves toward a beach stage"],
                context=["wide daylight beach shot"],
            ),
            _visual_observation(
                "scene-2",
                4000,
                8000,
                actions=["A hand holds a phone showing a ticket page"],
                context=["close-up phone screen"],
            ),
        ]
        _set_visual_evidence(outputs, observations)
        return generation_input, outputs, ids, "de"

    raise ValueError(f"unknown acceptance fixture {name}")


ACCEPTANCE_FIXTURES = (
    "silent-product-demo",
    "spoken-ad-ocr",
    "visual-evidence-missing",
    "long-script-short-video",
    "qualified-claim",
)


def fold(state: dict[str, Any], update: dict[str, Any]) -> None:
    """Apply a node update with the real state reducer (catches conflicting writes)."""
    for key in ("workflow_artifact_ids", "node_outputs"):
        if key in update:
            state[key] = merge_node_maps(state.get(key), update[key])
    for key, value in update.items():
        if key not in {"workflow_artifact_ids", "node_outputs"}:
            state[key] = value


def summarize(node: str, payload: dict[str, Any]) -> None:
    out(f"  status={payload.get('status')} reason={payload.get('reason')}")
    if payload.get("status") == "unavailable":
        return
    if node == "N04":
        analysis = payload.get("source_strategy") or {}
        out(
            f"  objective={analysis.get('objective')} ({analysis.get('objective_provenance')})"
        )
        for obs in analysis.get("observations", [])[:9]:
            ev = ",".join(e["evidence_id"] for e in obs["evidence"])
            out(
                f"   - {obs['field']} [{obs['provenance']}/{obs['confidence']}] {obs['value'][:110]} <{ev}>"
            )
    elif node == "N14":
        out(f"  headline: {payload.get('headline')}")
        out(f"  primary_text: {str(payload.get('primary_text'))[:400]}")
        out(f"  cta: {payload.get('call_to_action')}")
        out(f"  hook: {payload.get('on_screen_hook')}")
        out(f"  captions: {payload.get('caption_lines')}")
        out(f"  voiceover: {payload.get('voiceover_text')!r}")
        out(f"  voiceover_required={payload.get('voiceover_required')}")
        audio = payload.get("audio_plan") or {}
        if audio:
            out(
                f"  audio plan: {audio.get('reason')} kinds={audio.get('speech_kinds')}"
            )
        vo = payload.get("voiceover_budget") or {}
        if vo and vo.get("action") != "not_required":
            out(
                f"  voiceover budget: target={vo['target_duration_ms']}ms "
                f"budget={vo['budget_ms']}ms max_words={vo['max_words']} "
                f"max_chars={vo['max_characters']} | initial={vo['initial_estimated_ms']}ms "
                f"({vo['initial_word_count']} words) -> final={vo['estimated_ms']}ms "
                f"({vo['word_count']} words, {vo['character_count']} chars) "
                f"action={vo['action']} within_budget={vo['within_budget']}"
            )
        out(f"  issues: {[i['code'] for i in payload.get('issues', [])]}")
        LocalizedCampaignDraft.model_validate(payload["legacy_campaign_draft"])
        if payload.get("legacy_short_draft"):
            LocalizedShortDraft.model_validate(payload["legacy_short_draft"])
            out(
                f"  legacy drafts valid; short title: {payload['legacy_short_draft']['localized_name']}"
            )
    elif node == "N15":
        edl_raw = payload.get("edit_decision_list")
        if edl_raw:
            edl = EditDecisionList.model_validate(edl_raw)
            out(
                f"  EDL valid: {len(edl.scenes)} scenes, ops={[s.operation for s in edl.scenes]}"
            )
            for s in edl.scenes:
                text = f" '{s.overlay_text}'" if s.overlay_text else ""
                out(
                    f"   - {s.output_start_ms:>6}ms {s.operation:<8} src {s.source_in_ms}-{s.source_out_ms} audio={s.audio_action}{text}"
                )
                for r in s.text_replacements:
                    b = r.box
                    out(
                        f"       replace {r.evidence_ids} {r.start_ms}-{r.end_ms}ms ({r.reason}) "
                        f"box=({b.x:.3f},{b.y:.3f},{b.width:.3f}x{b.height:.3f}) "
                        f"{r.source_text!r} -> {r.text!r}"
                    )
            total = sum(s.source_out_ms - s.source_in_ms for s in edl.scenes)
            out(
                f"  kept duration={total}ms end_card={any(s.operation == 'end_card' for s in edl.scenes)}"
            )
        summarize_edit_rules(payload)
        out(f"  plan_validation={payload.get('plan_validation')}")
        out(f"  self_check={payload.get('self_check')}")
        out("  non_translation_changes:")
        for change in payload.get("non_translation_changes") or []:
            out(f"   * {change}")
    elif node == "N17":
        out(
            f"  overall={payload.get('overall_status')} scores={payload.get('rubric_scores')}"
        )
        out(
            f"  needs_revision={payload.get('needs_revision')} strategy_change={payload.get('strategy_change_required')}"
        )
        for item in payload.get("actionable_issues", [])[:8]:
            out(f"   - {item[:160]}")
    elif node == "N18":
        out(
            f"  revision_count={payload.get('revision_count')} fixed={payload.get('issues_fixed')} unresolved={payload.get('issues_unresolved')}"
        )
        out(f"  revised scores={payload.get('revised_rubric_scores')}")
        revised = payload.get("revised_copy") or {}
        if revised:
            out(f"  revised headline: {revised.get('headline')}")
            out(f"  revised cta: {revised.get('call_to_action')}")
            out(f"  revised captions: {revised.get('caption_lines')}")
        if (revised.get("voiceover_budget") or {}).get("budget_ms"):
            vo = revised["voiceover_budget"]
            out(
                f"  revised voiceover: {vo['estimated_ms']}ms <= budget {vo['budget_ms']}ms "
                f"({vo['action']}): {revised.get('voiceover_text')}"
            )
        edit = payload.get("revised_edit") or {}
        if edit.get("edit_decision_list"):
            edl = EditDecisionList.model_validate(edit["edit_decision_list"])
            out(
                f"  revised EDL valid: ops={[s.operation for s in edl.scenes]} self_check_passed={edit['self_check']['passed']}"
            )
            summarize_edit_rules(edit)
        out(
            f"  revised verdict: overall={payload.get('revised_overall_status')} "
            f"remaining={len(payload.get('remaining_actionable_issues') or [])}"
        )


def summarize_edit_rules(payload: dict[str, Any]) -> None:
    rules = payload.get("edit_rules") or {}
    if not rules:
        return
    if rules.get("mode") == "minimal_change":
        out(
            f"  minimal_change no_change={rules['no_change']} "
            f"output={rules['output_duration_ms']}ms source={rules['source_duration_ms']}ms"
        )
        audio = rules["audio_plan"]
        out(f"  audio: required_vo={audio['voiceover_required']} {audio['reason']}")
        out(f"  speech kinds: {audio.get('speech_kinds')}")
        card = rules.get("end_card") or {}
        out(
            f"  end card: decision={card.get('decision')} benefit={card.get('benefit')} "
            f"reason={card.get('reason')}"
        )
        for d in rules["on_screen_decisions"]:
            out(
                f"   {d['evidence_id']} {d['action']:<6} ({d['reason']}) "
                f"{d['source_text'][:60]!r} -> {d['localized_text']!r}"
            )
        for c in rules["strategy_conflicts"]:
            out(
                f"   FLAG {c['evidence_id']} {c['action']} '{c['text'][:60]}' ({c['reason']})"
            )
        out(f"  warnings: {payload.get('warnings')}")
        return
    out(
        f"  output={rules['output_duration_ms']}ms target={rules['target_output_ms']}ms "
        f"required={rules['required_output_ms']}ms (min {rules['minimum_output_ms']}ms, "
        f"voiceover est. {rules['voiceover_estimated_ms']}ms)"
    )
    for cap in rules["captions"]:
        box = cap["box"]
        out(
            f"   caption #{cap['output_index']} {cap['source_scene_id']} "
            f"{cap['duration_ms']}ms {cap['characters']}ch {cap['chars_per_second']}cps "
            f"box=({box['x']},{box['y']},{box['width']}x{box['height']}) "
            f"covers={cap['covers_source_text_ids']} '{cap['text']}'"
        )
    for conflict in rules["strategy_conflicts"]:
        out(
            f"   conflict {conflict['evidence_id']} {conflict['start_ms']}-{conflict['end_ms']}ms "
            f"action={conflict['action']} '{conflict['text'][:60]}' ({conflict['reason']})"
        )
    for leak in rules["source_text_leakage"]:
        out(
            f"   leakage {leak['evidence_id']} reason={leak['reason']} "
            f"scenes={leak['output_scene_indexes']} conflict={leak['strategy_conflict']} "
            f"'{leak['text'][:60]}'"
        )
    card = rules["end_card"]
    out(
        f"   end card {card['source_scene_id']} {card['source_in_ms']}-{card['source_out_ms']}ms "
        f"box=({card['box']['x']},{card['box']['y']},{card['box']['width']}x{card['box']['height']})"
    )


def rules_check() -> int:
    """No provider: run N15's deterministic post-processing on the reel01 fixture
    with an adversarial brief (tiny captioned scene, over-long caption, the artist
    poster kept and chosen as end-card background)."""
    from app.infrastructure.workflows.campaign_generation.creative.edit_rules import (
        StrategyTextRules,
    )
    from app.infrastructure.workflows.campaign_generation.creative.edl import (
        EditRulesInput,
        build_video_edit_plan,
        to_edit_decision_list,
    )
    from app.infrastructure.workflows.campaign_generation.creative.inputs import (
        read_placement,
        read_source_media,
        read_source_text,
    )
    from app.infrastructure.workflows.campaign_generation.creative.llm import (
        EditBriefResponse,
    )

    _, outputs, _ = reel01_fixture("ro")
    state = cast(Any, {"node_outputs": outputs})
    media = read_source_media(state)
    assert media is not None
    text, placement = read_source_text(state), read_placement(state)
    brief = EditBriefResponse.model_validate(
        {
            "sequence": [
                {
                    "scene_id": "scene-2",
                    "caption_text": "5 zile de hip-hop la mare, la NIBIRU",
                    "rationale": "tiny captioned scene",
                },
                {
                    "scene_id": "scene-1",
                    "source_in_ms": 2000,
                    "source_out_ms": 3500,
                    "caption_text": "Biletele sunt deja disponibile, iar line-up-ul urmează",
                    "rationale": "over-long caption",
                },
                {"scene_id": "scene-3", "rationale": "short uncaptioned scene"},
                {
                    "scene_id": "scene-4",
                    "source_in_ms": 33000,
                    "source_out_ms": 42606,
                    "caption_text": "Ne vedem la mare",
                    "rationale": "keeps the artist poster",
                },
            ],
            "end_card_scene_id": "scene-4",
            "end_card_text": "Bilete pe beach-please.ro",
            "rationale": "adversarial smoke brief",
        }
    )
    n12 = outputs["N12"]
    built = build_video_edit_plan(
        brief,
        media=media,
        placement=placement,
        language_code="ro",
        cta="beach-please.ro",
        strategy_id=uuid.uuid4(),
        copy_artifact_id=uuid.uuid4(),
        allowed_evidence=set(),
        on_screen=text.on_screen,
        rules=EditRulesInput(
            strategy=StrategyTextRules(
                brand_constraints=n12["brand_constraints"],
                unresolved_claims=n12["unresolved_claims"],
                scene_instructions=n12["scene_instructions"],
                approved_text=f"{n12['hook']} {n12['positioning']}",
            ),
            fallback_captions=["5 zile de hip-hop la mare", "NIBIRU, Costinești"],
            voiceover_estimated_ms=11_000,
            target_output_ms=15_000,
        ),
    )
    edl = to_edit_decision_list(
        built.plan, end_card_index=built.end_card_index, placement=placement, cta="x"
    )
    out(f"rules-check: EDL valid, {len(edl.scenes)} scenes")
    for scene in edl.scenes:
        out(
            f"   - {scene.output_start_ms:>6}ms {scene.operation:<8} "
            f"src {scene.source_in_ms}-{scene.source_out_ms} {scene.overlay_text!r}"
        )
    summarize_edit_rules({"edit_rules": built.report})
    for change in built.non_translation_changes:
        out(f"   * {change}")
    ok = all(c["within_limits"] for c in built.report["captions"]) and not any(
        leak["strategy_conflict"] for leak in built.report["source_text_leakage"]
    )
    out(f"rules-check passed={ok}")
    return 0 if ok else 1


def _chat_api_key() -> str | None:
    setting = {
        "openai": settings.OPENAI_API_KEY,
        "anthropic": settings.ANTHROPIC_API_KEY,
        "gemini": settings.GEMINI_API_KEY,
    }.get(settings.AI_PROVIDER)
    return setting.get_secret_value() if setting is not None else None


async def run(
    live: bool,
    model: str | None,
    force_revision: bool,
    fixture_name: str = "builtin",
    target: str = "bg",
) -> SmokeRunResult:
    if fixture_name in ACCEPTANCE_FIXTURES:
        generation_input, outputs, ids, target = acceptance_fixture(fixture_name)
    elif fixture_name == "reel01":
        generation_input, outputs, ids = reel01_fixture(target)
    else:
        generation_input, outputs, ids = fixture(target)
    input_outputs = copy.deepcopy(outputs)
    out(
        f"fixture={fixture_name} target={target} org={generation_input.organization_id} live={live}"
    )
    api_key = _chat_api_key()
    if live and not api_key:
        out(f"{settings.AI_PROVIDER} API key is not configured; live mode blocked.")
        empty = FakePersistence()
        return SmokeRunResult(2, {}, empty, input_outputs, uuid.uuid4())
    run_row = CampaignWorkflowRun(
        organization_id=generation_input.organization_id,
        campaign_id=generation_input.campaign_id,
        generation_id=generation_input.generation_id,
        country_code=generation_input.target_country_code,
        input_hash="0" * 64,
        snapshot={},
        status=WorkflowStatus.RUNNING,
    )
    persistence = FakePersistence()
    ai_model = model or settings.AI_MODEL
    client: Any = (
        FallbackAIClient(
            build_client(settings.AI_PROVIDER, api_key),
            configured_fallback_models(ai_model),
        )
        if live and api_key
        else FakeAI(fixture_name)
    )
    deps = CampaignGraphDeps(
        session=cast(Any, None),
        persistence=cast(Any, persistence),
        run=run_row,
        ai=client,
        ai_provider=settings.AI_PROVIDER,
        ai_model=ai_model,
        gemini_api_key=None,
        storage=cast(Any, None),
        prompts=FileCampaignGenerationPromptService(),
        work_dir=Path("/tmp/creative-smoke"),
    )
    out(f"run_id={run_row.id} model={deps.ai_model}")
    state: dict[str, Any] = {
        "generation_input": generation_input,
        "workflow_run_id": run_row.id,
        "workflow_artifact_ids": dict(ids),
        "node_outputs": dict(outputs),
    }
    nodes = [
        ("N04", build_analyze_source_strategy_graph_node(deps)),
        ("N14", build_draft_localized_copy_graph_node(deps)),
        ("N15", build_plan_video_edit_graph_node(deps)),
        ("N17", build_evaluate_draft_graph_node(deps)),
        ("N18", build_revise_draft_once_graph_node(deps)),
    ]
    try:
        for node_id, node in nodes:
            started = time.monotonic()
            update = await node(cast(Any, state))
            elapsed = time.monotonic() - started
            fold(state, update)
            payload = update.get("node_outputs", {}).get(node_id, {})
            n17 = state["node_outputs"].get("N17", {})
            if (
                force_revision
                and node_id == "N17"
                and n17.get("status") == "ready"
                and not n17.get("needs_revision")
            ):
                # Smoke-only: exercise the live N18 path even when N17 passes.
                injected = "cultural_fit (1/2): Add travel framing from Varna/Ruse and the EUR price to the headline."
                state["node_outputs"]["N17"] = {
                    **n17,
                    "needs_revision": True,
                    "actionable_issues": [*n17.get("actionable_issues", []), injected],
                }
                out(f"  [smoke] injected actionable issue for N18: {injected}")
            attempt = next(
                a for a in reversed(persistence.attempts) if a.node_id == node_id
            )
            artifact = next(
                a for a in reversed(persistence.artifacts) if a.node_id == node_id
            )
            assert artifact.payload == payload, (
                "persisted payload must equal returned payload"
            )
            out(
                f"\n== {node_id} ({elapsed:.1f}s) artifact={artifact.id} prompt={attempt.prompt_id} usage={attempt.usage}"
            )
            if update.get("stage_errors"):
                out(f"  stage_errors={update['stage_errors']}")
            summarize(node_id, payload)
    finally:
        await client.aclose()
    n14_now = state["node_outputs"].get("N14", {})
    n15_now = state["node_outputs"].get("N15", {})
    out(
        f"state after N18: N14 revision={n14_now.get('revision')} "
        f"N15 revision={n15_now.get('revision')} "
        f"(N14 id={state['workflow_artifact_ids'].get('N14')})"
    )
    failed = [a for a in persistence.attempts if a.status == "failed"]
    out(
        f"\nattempts={len(persistence.attempts)} artifacts={len(persistence.artifacts)} failed={[(a.node_id, a.error) for a in failed]}"
    )
    out(
        f"artifact versions by node: {sorted({a.node_id for a in persistence.artifacts})} "
        f"N14x{sum(a.node_id == 'N14' for a in persistence.artifacts)} N15x{sum(a.node_id == 'N15' for a in persistence.artifacts)}"
    )
    counted: dict[str, Any] = {}
    for a in persistence.attempts:
        if a.status == "succeeded" and a.node_id not in counted:
            counted[a.node_id] = (
                a  # first version per node; N18 carries its own re-plan/re-eval usage
            )
    total_in = sum(
        int((a.usage or {}).get("input_tokens", 0)) for a in counted.values()
    )
    total_out = sum(
        int((a.usage or {}).get("output_tokens", 0)) for a in counted.values()
    )
    out(f"tokens total in={total_in} out={total_out}")
    return SmokeRunResult(
        0 if not failed else 1,
        state,
        persistence,
        input_outputs,
        run_row.id,
    )


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True, default=str)
        + "\n",
        encoding="utf-8",
    )


def export_run_artifacts(
    result: SmokeRunResult,
    directory: Path,
    *,
    fixture_name: str,
    target: str,
    live: bool,
    model: str | None,
) -> Path:
    """Save the latest artifact payload per node plus inputs and attempt metadata.

    The directory is the comparison unit: keep one as the baseline and write a
    later prompt/config/model run beside it as the candidate.
    """
    run_dir = directory / fixture_name
    latest: dict[str, Any] = {}
    versions: dict[str, int] = {}
    for artifact in result.persistence.artifacts:
        versions[artifact.node_id] = versions.get(artifact.node_id, 0) + 1
        latest[artifact.node_id] = artifact
    for node_id, artifact in sorted(latest.items()):
        _write_json(run_dir / f"{node_id}.json", artifact.payload)
    _write_json(run_dir / "_inputs.json", result.inputs)
    _write_json(
        run_dir / "_run.json",
        {
            "fixture": fixture_name,
            "target_language": target,
            "live": live,
            "model": model or settings.AI_MODEL,
            "run_id": str(result.run_id),
            "artifact_versions": versions,
            "attempts": [
                {
                    "node_id": attempt.node_id,
                    "status": attempt.status,
                    "prompt_id": attempt.prompt_id,
                    "usage": attempt.usage,
                    "error": attempt.error,
                }
                for attempt in result.persistence.attempts
            ],
        },
    )
    return run_dir


def _load_artifact_set(directory: Path) -> dict[str, Any]:
    payloads: dict[str, Any] = {}
    for path in sorted(directory.glob("N*.json")):
        payloads[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return payloads


def _stable(value: Any) -> Any:
    """Remove volatile object identity while keeping contract-relevant fields."""
    if isinstance(value, dict):
        volatile = {
            "strategy_hash",
            "copy_artifact_id",
            "previous_copy_artifact_id",
            "previous_edit_artifact_id",
            "evaluated_copy_artifact_id",
            "evaluated_edit_artifact_id",
            "revised_copy_artifact_id",
            "revised_edit_artifact_id",
        }
        return {
            key: _stable(item)
            for key, item in sorted(value.items())
            if key not in volatile
        }
    if isinstance(value, list):
        return [_stable(item) for item in value]
    if isinstance(value, str):
        try:
            uuid.UUID(value)
        except ValueError:
            return value
        return "<uuid>"
    return value


def _technical_summary(payloads: dict[str, Any]) -> dict[str, Any]:
    copy_payload = payloads.get("N14") or {}
    edit_payload = payloads.get("N15") or {}
    evaluation_payload = payloads.get("N17") or {}
    voiceover = copy_payload.get("voiceover_budget") or {}
    rules = edit_payload.get("edit_rules") or {}
    captions = rules.get("captions") or []
    scenes = (edit_payload.get("video_edit_plan") or {}).get("scenes") or []
    return {
        "copy": {
            "status": copy_payload.get("status"),
            "issue_codes": [
                item.get("code") for item in copy_payload.get("issues") or []
            ],
            "claim_refs": copy_payload.get("claim_refs"),
            "evidence_ids": copy_payload.get("evidence_ids"),
            "voiceover": {
                "action": voiceover.get("action"),
                "initial_estimated_ms": voiceover.get("initial_estimated_ms"),
                "estimated_ms": voiceover.get("estimated_ms"),
                "budget_ms": voiceover.get("budget_ms"),
                "within_budget": voiceover.get("within_budget"),
            },
        },
        "edit": {
            "status": edit_payload.get("status"),
            "validation_status": (edit_payload.get("plan_validation") or {}).get(
                "status"
            ),
            "self_check_passed": (edit_payload.get("self_check") or {}).get("passed"),
            "output_duration_ms": rules.get("output_duration_ms"),
            "captions": len(captions),
            "max_caption_cps": max(
                [float(item.get("chars_per_second") or 0) for item in captions] or [0]
            ),
            "source_text_leakage": len(rules.get("source_text_leakage") or []),
            "visual_evidence_ids_in_plan": sorted(
                {
                    evidence
                    for scene in scenes
                    for evidence in scene.get("evidence_ids") or []
                    if str(evidence).startswith("vis-")
                }
            ),
            "warnings": edit_payload.get("warnings"),
        },
        "evaluation": {
            "overall_status": evaluation_payload.get("overall_status"),
            "needs_revision": evaluation_payload.get("needs_revision"),
            "strategy_change_required": evaluation_payload.get(
                "strategy_change_required"
            ),
            "actionable_issue_count": len(
                evaluation_payload.get("actionable_issues") or []
            ),
        },
    }


def compare_artifact_sets(baseline_dir: Path, candidate_dir: Path) -> int:
    """Compare saved baseline/candidate copy and scene-plan artifacts."""
    baseline = _load_artifact_set(baseline_dir)
    candidate = _load_artifact_set(candidate_dir)
    if not baseline or not candidate:
        out("compare: both directories must contain saved N*.json artifact payloads")
        return 2
    out(f"baseline={baseline_dir} nodes={sorted(baseline)}")
    out(f"candidate={candidate_dir} nodes={sorted(candidate)}")
    missing = (set(baseline) ^ set(candidate)) & {"N04", "N14", "N15", "N17", "N18"}
    if missing:
        out(f"compare: node artifact presence differs: {sorted(missing)}")

    out("\nTECHNICAL / DETERMINISTIC CHECK DELTAS")
    base_tech = _technical_summary(baseline)
    cand_tech = _technical_summary(candidate)
    for node_group in ("copy", "edit", "evaluation"):
        if base_tech[node_group] == cand_tech[node_group]:
            out(f"  {node_group}: unchanged")
        else:
            out(f"  {node_group} baseline: {json.dumps(base_tech[node_group], ensure_ascii=False, sort_keys=True)}")
            out(f"  {node_group} candidate: {json.dumps(cand_tech[node_group], ensure_ascii=False, sort_keys=True)}")

    out("\nSEMANTIC REVIEW SIGNALS (advisory; not technical pass/fail)")
    for label, payloads in (("baseline", baseline), ("candidate", candidate)):
        evaluation = payloads.get("N17") or {}
        out(
            f"  {label}: rubric={evaluation.get('rubric_scores')} "
            f"unknown={evaluation.get('unknown_dimensions')} "
            f"overall={evaluation.get('overall_status')}"
        )

    for node_id in ("N14", "N15"):
        if node_id not in baseline or node_id not in candidate:
            continue
        before = json.dumps(
            _stable(baseline[node_id]), indent=2, ensure_ascii=False, sort_keys=True
        ).splitlines()
        after = json.dumps(
            _stable(candidate[node_id]), indent=2, ensure_ascii=False, sort_keys=True
        ).splitlines()
        diff = list(
            difflib.unified_diff(
                before,
                after,
                fromfile=f"baseline/{node_id}.json",
                tofile=f"candidate/{node_id}.json",
                lineterm="",
            )
        )
        out(f"\nSTRUCTURED DIFF {node_id}: {'no differences' if not diff else ''}")
        for line in diff[:240]:
            out(line)
        if len(diff) > 240:
            out(f"  ... {len(diff) - 240} more diff lines")

    out("\nHUMAN SEMANTIC RATING FORM (fill manually; do not infer ad performance)")
    for dimension in (
        "hook clarity",
        "audience fit",
        "claim/offer fidelity",
        "visual evidence use",
        "language naturalness",
        "edit rationale quality",
    ):
        out(f"  {dimension}: baseline __/5 candidate __/5 notes: ____")
    return 1 if missing else 0


def acceptance_failures(fixture_name: str, result: SmokeRunResult) -> list[str]:
    """Scenario-specific acceptance invariants for the dry-run fixture set."""
    failures: list[str] = []
    state = result.state
    inputs = result.inputs
    n03 = inputs.get("N03") or {}
    n04 = state.get("node_outputs", {}).get("N04") or {}
    n14 = state.get("node_outputs", {}).get("N14") or {}
    n15 = state.get("node_outputs", {}).get("N15") or {}
    if result.exit_code:
        failures.append(f"node run failed with exit code {result.exit_code}")
    if n04.get("status") != "ready":
        failures.append(f"N04 status is {n04.get('status')}, expected ready")

    catalog_ids = {
        item.get("evidence_id") for item in n04.get("evidence_catalog") or []
    }
    visual_count = len(n03.get("visual_scene_observations") or [])
    speech_count = len(n03.get("speech_segments") or [])
    ocr_count = len(n03.get("on_screen_text") or [])

    if fixture_name == "silent-product-demo":
        if speech_count or ocr_count:
            failures.append("silent fixture unexpectedly contains speech or OCR")
        if not visual_count:
            failures.append("silent fixture has no visual observations")
        if not any(str(item).startswith("vis-") for item in catalog_ids):
            failures.append("N04 evidence catalog lacks resolvable visual evidence ids")
    elif fixture_name == "spoken-ad-ocr":
        if not (speech_count and ocr_count and visual_count):
            failures.append("spoken/OCR fixture lacks speech, OCR or visual evidence")
    elif fixture_name == "visual-evidence-missing":
        warnings = "\n".join(
            str(item)
            for item in [
                *(n04.get("warnings") or []),
                *(n15.get("warnings") or []),
            ]
        ).casefold()
        if "missing" not in warnings:
            failures.append("missing visual evidence is not surfaced as a warning")
        if "low-confidence" not in warnings and "low confidence" not in warnings:
            failures.append("low-confidence visual evidence is not surfaced as a warning")
    elif fixture_name == "long-script-short-video":
        budget = n14.get("voiceover_budget") or {}
        initial = int(budget.get("initial_estimated_ms") or 0)
        budget_ms = int(budget.get("budget_ms") or 0)
        if not (initial and budget_ms and initial > budget_ms):
            failures.append("long-script fixture did not start over the voiceover budget")
        if budget.get("within_budget") is not True:
            failures.append("final voiceover estimate is not within budget")
        if budget.get("action") == "within_budget":
            failures.append("long script was not shortened or cut")
    elif fixture_name == "qualified-claim":
        issue_codes = {item.get("code") for item in n14.get("issues") or []}
        immutable = n14.get("immutable_campaign_context") or {}
        if "claim-leakproof" not in (n14.get("claim_refs") or []):
            failures.append("approved claim reference was not carried into N14")
        if "claim_qualifier_missing" in issue_codes:
            failures.append("qualified claim was reported as missing its qualifier")
        if "approved claim records unavailable" in (immutable.get("unknowns") or []):
            failures.append("immutable approved claims were not consumed")

    if fixture_name != "visual-evidence-missing" and n15.get("status") == "unavailable":
        failures.append(f"N15 unexpectedly unavailable: {n15.get('reason')}")
    return list(dict.fromkeys(failures))


async def run_acceptance(
    *, live: bool, model: str | None, export_dir: Path | None
) -> int:
    worst = 0
    for fixture_name in ACCEPTANCE_FIXTURES:
        result = await run(live, model, False, fixture_name, "bg")
        failures = acceptance_failures(fixture_name, result)
        if export_dir is not None:
            export_run_artifacts(
                result,
                export_dir,
                fixture_name=fixture_name,
                target=result.state.get("generation_input").target_language_code
                if result.state.get("generation_input")
                else "unknown",
                live=live,
                model=model,
            )
        verdict = "PASS" if not failures else "FAIL"
        out(f"\nACCEPTANCE {fixture_name}: {verdict}")
        for failure in failures:
            out(f"  - {failure}")
        if failures or result.exit_code:
            worst = 1
    out(
        "\nSemantic quality is reported separately above through rubric/output "
        "summaries; these acceptance results are deterministic contract checks, "
        "not predictions of creative performance."
    )
    return worst


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="call the configured AI provider"
    )
    parser.add_argument(
        "--model",
        default=None,
        help="override settings.AI_MODEL (e.g. exhausted quota)",
    )
    parser.add_argument(
        "--force-revision",
        action="store_true",
        help="smoke only: inject an actionable N17 issue so N18 revises",
    )
    parser.add_argument(
        "--fixture",
        choices=["builtin", "reel01", *ACCEPTANCE_FIXTURES],
        default="builtin",
        help="fixture input set; acceptance fixtures are sanitized synthetic upstream payloads",
    )
    parser.add_argument(
        "--target-language", choices=sorted(TARGETS), default="bg", help="target"
    )
    parser.add_argument(
        "--rules-check",
        action="store_true",
        help="no provider: deterministic N15 rules on reel01 with an adversarial brief",
    )
    parser.add_argument(
        "--acceptance",
        action="store_true",
        help="run the five visual/copy/timing acceptance fixtures",
    )
    parser.add_argument(
        "--export-artifacts",
        type=Path,
        default=None,
        help="directory in which to save latest artifact payloads for baseline/candidate comparison",
    )
    parser.add_argument(
        "--compare-artifacts",
        nargs=2,
        type=Path,
        metavar=("BASELINE_DIR", "CANDIDATE_DIR"),
        default=None,
        help="compare two saved artifact-set directories and print structured diffs",
    )
    args = parser.parse_args()
    if args.rules_check:
        return rules_check()
    if args.compare_artifacts:
        return compare_artifact_sets(*args.compare_artifacts)
    if args.acceptance:
        return asyncio.run(
            run_acceptance(
                live=args.live,
                model=args.model,
                export_dir=args.export_artifacts,
            )
        )
    result = asyncio.run(
        run(
            args.live,
            args.model,
            args.force_revision,
            args.fixture,
            args.target_language,
        )
    )
    if args.export_artifacts is not None and result.state:
        export_run_artifacts(
            result,
            args.export_artifacts,
            fixture_name=args.fixture,
            target=args.target_language,
            live=args.live,
            model=args.model,
        )
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
