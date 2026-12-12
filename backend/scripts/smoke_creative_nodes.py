"""Smoke-run the creative graph slice N04 -> N14 -> N15 -> N17 -> N18.

Uses an in-memory fake persistence (no DB rows) and hand-written upstream
payloads (N01/N02/N03/N11/N12) for a Beach, Please! festival reel adapted from
Romania (ro) to Bulgaria (bg). ``--live`` calls the configured AI provider
(Gemini); without it the script only validates the fixture contracts.

    docker compose exec -T backend sh -c \
      'cd /app && uv run python scripts/smoke_creative_nodes.py --live'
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


def fixture() -> tuple[
    CountryGenerationInput, dict[str, dict[str, Any]], dict[str, uuid.UUID]
]:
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
        target_country_code="BG",
        target_country_name="Bulgaria",
        target_language_code="bg",
        target_language_name="Bulgarian",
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
        out(f"  issues: {[i['code'] for i in payload.get('issues', [])]}")
        LocalizedCampaignDraft.model_validate(payload["legacy_campaign_draft"])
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
        out(f"  plan_validation={payload.get('plan_validation')}")
        out(f"  self_check={payload.get('self_check')}")
        out(f"  non_translation_changes={payload.get('non_translation_changes')}")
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
        edit = payload.get("revised_edit") or {}
        if edit.get("edit_decision_list"):
            edl = EditDecisionList.model_validate(edit["edit_decision_list"])
            out(
                f"  revised EDL valid: ops={[s.operation for s in edl.scenes]} self_check_passed={edit['self_check']['passed']}"
            )


async def run(live: bool, model: str | None, force_revision: bool) -> int:
    generation_input, outputs, ids = fixture()
    out(
        f"fixture=beach-please-ro-bg-v1 org={generation_input.organization_id} live={live}"
    )
    if live and settings.GEMINI_API_KEY is None:
        out("GEMINI_API_KEY is not configured; live mode blocked.")
        return 2
    run_row = CampaignWorkflowRun(
        organization_id=generation_input.organization_id,
        campaign_id=generation_input.campaign_id,
        generation_id=generation_input.generation_id,
        country_code="BG",
        input_hash="0" * 64,
        snapshot={},
        status=WorkflowStatus.RUNNING,
    )
    persistence = FakePersistence()
    client: Any = (
        build_client("gemini", settings.GEMINI_API_KEY.get_secret_value())
        if live and settings.GEMINI_API_KEY is not None
        else FakeAI()
    )
    deps = CampaignGraphDeps(
        session=cast(Any, None),
        persistence=cast(Any, persistence),
        run=run_row,
        ai=client,
        ai_provider="gemini",
        ai_model=model or settings.AI_MODEL,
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
    args = parser.parse_args()
    return asyncio.run(run(args.live, args.model, args.force_revision))


if __name__ == "__main__":
    raise SystemExit(main())
