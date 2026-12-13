"""Smoke-run the creative graph slice N04 -> N14 -> N15 -> N17 -> N18.

Uses an in-memory fake persistence (no DB rows) and one of two fixtures:

* ``builtin`` - hand-written upstream payloads (N01/N02/N03/N11/N12) for a
  Romanian-source Beach, Please! reel (24 s, OCR boxes); target bg by default.
* ``reel01`` - real N02/N03/N12 payloads captured for Short "Reel 01"
  (English source, 42.6 s, persistent POV caption naming an artist, artist
  poster at the end; N12 insufficient_evidence approved at N13), stored in
  ``scripts/fixtures/creative-reel01-en-v1.json`` (no Gemini call needed).

``--live`` calls the configured chat provider (settings.AI_PROVIDER/AI_MODEL with
AI_MODEL_FALLBACKS); without it the script only validates the fixture contracts.

    docker compose exec -T backend sh -c \
      'cd /app && uv run python scripts/smoke_creative_nodes.py --live \
         --fixture reel01 --target-language ro'
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import uuid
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
        "primary_text": "Beach, Please! 2027 - 9-12 юли, Костинещи. Early Bird: 549 RON (~110 EUR).",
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


class FakeAI:
    """Dry-run provider: returns canned structured output per response model."""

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
            parsed=_CANNED[response_model.__name__],
            usage=Usage(input_tokens=1, output_tokens=1),
        )

    async def aclose(self) -> None:
        return None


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
                    "start_ms": a,
                    "end_ms": b,
                    "representative_frame_ms": (a + b) // 2,
                    "score": 0.6,
                }
                for a, b in scenes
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
) -> int:
    if fixture_name == "reel01":
        generation_input, outputs, ids = reel01_fixture(target)
    else:
        generation_input, outputs, ids = fixture(target)
    out(
        f"fixture={fixture_name} target={target} org={generation_input.organization_id} live={live}"
    )
    api_key = _chat_api_key()
    if live and not api_key:
        out(f"{settings.AI_PROVIDER} API key is not configured; live mode blocked.")
        return 2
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
        else FakeAI()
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
    return 0 if not failed else 1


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
        choices=["builtin", "reel01"],
        default="builtin",
        help="builtin (ro source, hand-written) or reel01 (real en-source payloads)",
    )
    parser.add_argument(
        "--target-language", choices=sorted(TARGETS), default="bg", help="target"
    )
    parser.add_argument(
        "--rules-check",
        action="store_true",
        help="no provider: deterministic N15 rules on reel01 with an adversarial brief",
    )
    args = parser.parse_args()
    if args.rules_check:
        return rules_check()
    return asyncio.run(
        run(
            args.live,
            args.model,
            args.force_revision,
            args.fixture,
            args.target_language,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
