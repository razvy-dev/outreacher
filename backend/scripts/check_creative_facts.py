"""Deterministic N17 fact checks on the reel01 fixture (no automated tests).

--dry-run (default): run the validators offline on the real reel01 RO copy
(``output/pipeline/creative-smoke-reel01-ro.txt``) against (a) the fixture's
product record, (b) the seeded organization record (``tickets.beach-please.ro``),
and deliberately broken variants; prints a results table.

--live: one real N17 call (OpenAI via settings.AI_PROVIDER) on the reel01 fixture
with the same RO copy and EDL, in-memory persistence, prints ``fact_checks``.

Run from repo root:
  docker compose exec -T backend sh -c 'cd /app && uv run python scripts/check_creative_facts.py --dry-run'
  docker compose exec -T backend sh -c 'cd /app && uv run python scripts/check_creative_facts.py --live --fixture reel01'
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).parent))

from app.infrastructure.workflows.campaign_generation.creative.evaluation_service import (  # noqa: E402
    apply_fact_checks,
    build_evaluation_input,
    fact_check_draft,
    summarize,
    video_context,
)
from app.infrastructure.workflows.campaign_generation.creative.inputs import (  # noqa: E402
    read_strategy,
)
from app.infrastructure.workflows.campaign_generation.nodes.evaluate_draft import (  # noqa: E402
    RUBRIC_DIMENSIONS,
    DraftEvaluation,
    RubricFinding,
)

REEL01 = Path(__file__).parent / "fixtures" / "creative-reel01-en-v1.json"

# Real N14/N15 output of run 553147d6 (output/pipeline/creative-smoke-reel01-ro.txt).
GOOD_COPY: dict[str, Any] = {
    "status": "review_required",
    "target_language_code": "ro",
    "target_language_name": "Romanian",
    "headline": "Beach, Please! 2027: 5 zile de hip-hop la mare",
    "primary_text": (
        "Beach, Please! revine la NIBIRU, în Costinești, între 7–11 iulie 2027. Te "
        "așteaptă 5 zile de hip-hop la mare, într-un cadru făcut pentru gașcă, vibe "
        "și vară pe litoral.\n\nLine-up-ul urmează să fie anunțat. Biletele sunt deja "
        "disponibile pe beach-please.ro, de la 189 EUR.\n\n14+."
    ),
    "call_to_action": "Intră pe beach-please.ro și ia-ți biletul de la 189 EUR",
    "on_screen_hook": "5 zile de hip-hop la mare",
    "caption_lines": [
        "5 zile de hip-hop la mare",
        "Beach, Please! revine la NIBIRU",
        "Costinești, 7–11 iulie 2027",
        "Line-up-ul urmează",
        "Bilete de la 189 EUR",
        "Pe beach-please.ro",
        "14+",
    ],
    "voiceover_text": (
        "5 zile de hip-hop la mare. Beach, Please! revine la NIBIRU, în Costinești, "
        "între 7 și 11 iulie 2027. Bilete de la 189 EUR."
    ),
    "issues": [],
    "claim_refs": [],
}
ASSET = "de39f0cd-95b2-4686-b4a9-524de581828d"
GOOD_EDIT: dict[str, Any] = {
    "status": "review_required",
    "edit_decision_list": {
        "scenes": [
            {
                "operation": "caption",
                "source_in_ms": 0,
                "source_out_ms": 5000,
                "overlay_text": "5 zile de hip-hop la mare",
                "audio_action": "keep",
            },
            {
                "operation": "caption",
                "source_in_ms": 20733,
                "source_out_ms": 27800,
                "overlay_text": "Beach, Please! revine la NIBIRU",
                "audio_action": "keep",
            },
            {
                "operation": "end_card",
                "source_in_ms": 16933,
                "source_out_ms": 19433,
                "overlay_text": "Line-up-ul urmează\n14+\nBilete de la 189 EUR\nbeach-please.ro",
                "audio_action": "keep",
            },
        ]
    },
    "edit_rules": {
        "captions": [
            {"output_index": 0, "text": "5 zile de hip-hop la mare"},
            {"output_index": 1, "text": "Beach, Please! revine la NIBIRU"},
        ],
        "end_card": {"text": "Line-up-ul urmează\n14+\nBilete de la 189 EUR"},
        "strategy_conflicts": [
            {
                "evidence_id": "ocr-4",
                "text": "KEN CARSON",
                "start_ms": 37800,
                "end_ms": 41800,
                "action": "trimmed",
            }
        ],
    },
}
# New-style minimal-change EDL: one full-length keep scene + in-place replacements.
KEEP_EDIT: dict[str, Any] = {
    "status": "review_required",
    "edit_decision_list": {
        "scenes": [
            {
                "operation": "keep",
                "source_in_ms": 0,
                "source_out_ms": 42606,
                "audio_action": "keep",
                "text_replacements": [
                    {
                        "text": "Bilete de la 189 EUR pe beach-please.ro",
                        "source_text": "GET YOUR TICKET NOW BEACH-PLEASE.RO",
                        "reason": "cta",
                    }
                ],
            }
        ]
    },
}
SEEDED_RECORD = [
    "Beach, Please! 2027: Festivalul hip-hop Beach, Please! la NIBIRU, 7–11 iulie "
    "2027, pe malul Mării Negre. Line-up-ul se anunță în curând. Bilete pe "
    "tickets.beach-please.ro, de la 189 EUR (prețul minim afișat pe "
    "beach-please.ro în decembrie 2026). Acces de la 14 ani."
]


def out(line: str = "") -> None:
    sys.stdout.write(line + "\n")


def load_fixture() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(REEL01.read_text(encoding="utf-8"))
    return data


def state_for() -> dict[str, Any]:
    from smoke_creative_nodes import reel01_fixture  # read-only reuse

    generation_input, outputs, ids = reel01_fixture("ro")
    return {
        "generation_input": generation_input,
        "workflow_artifact_ids": dict(ids),
        "node_outputs": dict(outputs),
    }


def run_case(
    data: dict[str, Any],
    *,
    copy: dict[str, Any],
    edit: dict[str, Any],
    product_facts: list[str],
) -> tuple[list[tuple[str, str]], str]:
    state = state_for()
    strategy, reason = read_strategy(cast(Any, state))
    assert strategy is not None, reason
    draft = build_evaluation_input(
        objective="ticket_sales",
        strategy=strategy,
        target_country="Romania",
        language_name="Romanian",
        source_analysis={},
        copy=copy,
        placement_status="unverified",
        placement_checks=[],
        critical_issues=[],
        copy_artifact_id=None,
        edit_artifact_id=None,
        product_facts=product_facts,
        source_text=data["source"]["original_text"],
        research_payload=None,
        source_media={"N02": data["N02"], "N03": data["N03"]},
    )
    report = fact_check_draft(draft, video_context(edit, {}))
    assert report is not None
    # Status path: a clean stub model evaluation (all 2/2, no issues) through the
    # same apply_fact_checks + summarize used by run_evaluation.
    stub = DraftEvaluation(
        rubric=[
            RubricFinding(dimension=d, score=2, reason="stub")  # type: ignore[arg-type]
            for d in sorted(RUBRIC_DIMENSIONS)
        ],
        overall_status="ready_for_revision",
    )
    outcome = summarize(apply_fact_checks(stub, report), stub, report.payload())
    actionable = sorted(
        {a.split(" ")[0] for a in outcome.actionable_issues if a.startswith("fact_")}
    )
    status = (
        f"{outcome.evaluation.overall_status} rev={outcome.needs_revision} "
        f"act={','.join(actionable) or '-'}"
    )
    return [(i.severity, f"{i.code}: {i.message}") for i in report.issues], status


def dry_run() -> int:
    data = load_fixture()
    facts = list(data["source"]["product_context"])

    def variant(**changes: Any) -> dict[str, Any]:
        return {**GOOD_COPY, **changes}

    cases: list[tuple[str, dict[str, Any], dict[str, Any], list[str], set[str]]] = [
        ("good copy, fixture record", GOOD_COPY, KEEP_EDIT, facts, set()),
        (
            "good copy, seeded org record",
            GOOD_COPY,
            KEEP_EDIT,
            SEEDED_RECORD,
            {"fact_url_host_mismatch"},
        ),
        (
            "wrong domain",
            variant(call_to_action="Ia-ți biletul pe beachplease-tickets.com"),
            KEEP_EDIT,
            facts,
            {"fact_url_unknown_domain"},
        ),
        (
            "invented price 149 EUR",
            variant(caption_lines=[*GOOD_COPY["caption_lines"], "Doar 149 EUR azi"]),
            KEEP_EDIT,
            facts,
            {"fact_unsupported_price"},
        ),
        (
            "invented count 3 scene",
            variant(headline="Beach, Please! 2027: 3 scene la mare"),
            KEEP_EDIT,
            facts,
            {"fact_unsupported_number"},
        ),
        (
            "English sentence in RO",
            variant(
                primary_text=GOOD_COPY["primary_text"]
                + "\nGet your tickets now, they are going fast and this is the one."
            ),
            KEEP_EDIT,
            facts,
            {"fact_wrong_language"},
        ),
        (
            "mixed script Руמния",
            variant(voiceover_text="Cel mai tare festival din Руמния."),
            KEEP_EDIT,
            facts,
            {"fact_mixed_script_word"},
        ),
        (
            "invented artist name",
            variant(primary_text=GOOD_COPY["primary_text"] + "\nCu Travis Scott live!"),
            KEEP_EDIT,
            facts,
            {"fact_unannounced_lineup_name"},
        ),
        (
            "replacement of the logo text",
            GOOD_COPY,
            {
                "edit_decision_list": {
                    "scenes": [
                        {
                            **KEEP_EDIT["edit_decision_list"]["scenes"][0],
                            "text_replacements": [
                                {
                                    "text": "Beach, Vă rog!",
                                    "source_text": "BEACH, PLEASE!",
                                    "reason": "source_language_message",
                                }
                            ],
                        }
                    ]
                }
            },
            facts,
            {"fact_replaced_brand_text"},
        ),
        (
            "old cut/reorder EDL over music",
            GOOD_COPY,
            GOOD_EDIT,
            facts,
            {"fact_music_edit", "fact_unjustified_edit"},
        ),
    ]
    out(f"{'case':34} {'expected':42} {'result':6} status-path (stub model eval)")
    failures = 0
    for name, copy, edit, product_facts, expected in cases:
        findings, status = run_case(
            data, copy=copy, edit=edit, product_facts=product_facts
        )
        # Ignore the reviewer warning about source-footage names (always present
        # on reel01: "KEN CARSON" stays visible in the unchanged footage).
        codes = {f.split(":")[0] for _, f in findings} - {"fact_source_artist_visible"}
        ok = codes == expected
        has_critical = any(sev == "critical" for sev, _ in findings)
        revisable = codes - {"fact_source_artist_visible"}
        ok = (
            ok
            and status.startswith("blocked") == has_critical
            and (" rev=True" in status) == bool(revisable)
            and all(c in status for c in revisable)
            and "fact_source_artist_visible" not in status
        )
        failures += not ok
        out(
            f"{name:34} {','.join(sorted(expected)) or 'none':42} {'OK' if ok else 'FAIL':6} {status}"
        )
        for severity, text in findings:
            out(f"    - [{severity}] {text[:170]}")
    out(f"\n{len(cases) - failures}/{len(cases)} cases as expected")
    return 1 if failures else 0


async def live() -> int:
    from smoke_creative_nodes import (  # read-only reuse of the smoke harness
        FakePersistence,
        _chat_api_key,
    )

    from app.core.config import settings
    from app.infrastructure.ai.messages import build_client
    from app.infrastructure.ai.prompts.loader import (
        FileCampaignGenerationPromptService,
    )
    from app.infrastructure.workflows.campaign_generation.creative import (
        build_evaluate_draft_graph_node,
    )
    from app.infrastructure.workflows.campaign_generation.models import (
        CampaignWorkflowRun,
        WorkflowStatus,
    )
    from app.infrastructure.workflows.campaign_generation.runtime import (
        CampaignGraphDeps,
    )

    api_key = _chat_api_key()
    if not api_key:
        out("API key missing; live mode blocked.")
        return 2
    state = state_for()
    gi = state["generation_input"]
    state["node_outputs"]["N14"] = GOOD_COPY
    state["node_outputs"]["N15"] = KEEP_EDIT
    state["workflow_artifact_ids"]["N14"] = uuid.uuid4()
    state["workflow_artifact_ids"]["N15"] = uuid.uuid4()
    run_row = CampaignWorkflowRun(
        organization_id=gi.organization_id,
        campaign_id=gi.campaign_id,
        generation_id=gi.generation_id,
        country_code=gi.target_country_code,
        input_hash="0" * 64,
        snapshot={},
        status=WorkflowStatus.RUNNING,
    )
    persistence = FakePersistence()
    client = build_client(settings.AI_PROVIDER, api_key)
    deps = CampaignGraphDeps(
        session=cast(Any, None),
        persistence=cast(Any, persistence),
        run=run_row,
        ai=client,
        ai_provider=settings.AI_PROVIDER,
        ai_model=settings.AI_MODEL,
        gemini_api_key=None,
        storage=cast(Any, None),
        prompts=FileCampaignGenerationPromptService(),
        work_dir=Path("/tmp/creative-facts"),
    )
    out(f"run_id={run_row.id} provider={settings.AI_PROVIDER} model={deps.ai_model}")
    try:
        update = await build_evaluate_draft_graph_node(deps)(cast(Any, state))
    finally:
        await client.aclose()
    payload = update.get("node_outputs", {}).get("N17", {})
    attempt = persistence.attempts[-1]
    out(
        f"N17 status={payload.get('status')} overall={payload.get('overall_status')} "
        f"needs_revision={payload.get('needs_revision')} prompt={attempt.prompt_id}"
        f" usage={attempt.usage} error={getattr(attempt, 'error', None)}"
    )
    out(
        "fact_checks="
        + json.dumps(payload.get("fact_checks"), ensure_ascii=False, indent=1)
    )
    out("model issues:")
    for issue in payload.get("provider_evaluation", {}).get("issues", []):
        out(f"  - [{issue['severity']}] {issue['code']}: {issue['message'][:160]}")
    out("actionable_issues:")
    for item in payload.get("actionable_issues", []):
        out(f"  - {item[:200]}")
    return 0 if payload.get("status") == "ready" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--fixture", default="reel01", choices=["reel01"])
    args = parser.parse_args()
    if args.live:
        return asyncio.run(live())
    return dry_run()


if __name__ == "__main__":
    raise SystemExit(main())
