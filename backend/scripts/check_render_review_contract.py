# ruff: noqa: T201
"""Fast contract check for N23 (WP2, minimal-change aware semantic review).

Builds the N23 review context for fixed scenarios (no DB, no network) and
asserts docs/plans/sebi/minimal-change-localization-plan.md contract C4:

- the context is valid JSON, under the size limit, and carries the intended
  changes and kept-on-purpose items (singing kept + text replacement,
  passthrough-like, unjustified change, huge N15 payload);
- the bounded context never emits cut-off JSON and records what was trimmed;
- every rich review issue maps to a ``SemanticReviewIssue``-valid dict, never
  ``critical``, with ``replacement_defect`` -> ``source_text_visible`` which is
  in N24's ``REPLACEMENT_FIX_CODES``;
- prompt ``campaign_generation.review_render_semantically`` v1.2 loads (faithful replacements).

Usage (from ``backend/``)::

    uv run python scripts/check_render_review_contract.py --dry-run
    uv run python scripts/check_render_review_contract.py --live --video <render.mp4>

``--live`` sends one explicit local MP4 plus the singing+replacement scenario
context to the configured Gemini media model once (no retry loop) and prints
the mapped issues. It needs ``GEMINI_API_KEY``. Exit code 1 on any failed check.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal

from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService
from app.infrastructure.workflows.campaign_generation.media_analysis.contracts import (
    IssueCategory,
    RenderReviewIssue,
    WireRenderReview,
    normalize_render_review,
    to_resolver_issue,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.review_render_semantically_node import (
    _MAX_CONTEXT_CHARS,
    PROMPT_ID,
    PROMPT_VERSION,
    build_review_context,
)
from app.infrastructure.workflows.campaign_generation.media_render.resolve_node import (
    REPLACEMENT_FIX_CODES,
)
from app.infrastructure.workflows.campaign_generation.nodes.review_render_semantically import (
    SemanticReviewIssue,
)

FAILURES: list[str] = []
SEVERITIES: tuple[tuple[Literal["critical", "major", "minor"], float], ...] = (
    ("critical", 0.95),
    ("major", 0.6),
    ("minor", 0.2),
)
GENERATION_INPUT = SimpleNamespace(
    target_country_code="RO",
    target_country_name="Romania",
    target_language_code="ro",
    target_language_name="Romanian",
    source_language_code="en",
    objective="Drive ticket sales for the tour.",
)
CATEGORIES: tuple[IssueCategory, ...] = (
    "source_language_leakage",
    "caption_error",
    "claim_mismatch",
    "brand",
    "cultural",
    "visual",
    "audio",
    "unjustified_change",
    "replacement_defect",
)


def check(label: str, condition: bool, detail: Any = "") -> None:
    print(
        f"  [{'ok' if condition else 'FAIL'}] {label}"
        + (f" -> {detail}" if not condition else "")
    )
    if not condition:
        FAILURES.append(label)


def decision(
    i: int, action: str, reason: str, *, text: str | None = None
) -> dict[str, Any]:
    return {
        "evidence_id": f"ev-{i}",
        "source_text": f"Source text number {i} " + "x" * 120,
        "action": action,
        "reason": reason,
        "localized_text": text,
        "start_ms": i * 100,
        "end_ms": i * 100 + 900,
        "box": None,
    }


def replacement(i: int, scene: int = 0) -> dict[str, Any]:
    return {
        "output_scene_index": scene,
        "text": f"Text localizat {i} " + "y" * 120,
        "source_text": f"Source text number {i} " + "x" * 120,
        "box": {"x": 0.1, "y": 0.1, "width": 0.3, "height": 0.1},
        "start_ms": i * 100,
        "end_ms": i * 100 + 900,
        "reason": "price_currency",
        "evidence_ids": [f"ev-{i}"],
    }


def singing_with_replacement() -> dict[str, Any]:
    return {
        "N03": {
            "music_present": True,
            "lyrics_present": True,
            "speech_kinds": {"singing": 6},
        },
        "N14": {
            "headline": "Bilete la turneu",
            "call_to_action": "Cumpara acum",
            "voiceover_text": None,
            "audio_plan": {"voiceover_required": False, "reason": "Singing kept."},
        },
        "N15": {
            "edit_rules": {
                "mode": "minimal_change",
                "no_change": False,
                "audio_plan": {
                    "voiceover_required": False,
                    "reason": "Source audio is music/singing; it is never replaced.",
                },
                "on_screen_decisions": [
                    decision(1, "change", "price_currency", text="Text localizat 1"),
                    decision(2, "keep", "brand_or_name"),
                    decision(3, "keep", "already_target_language"),
                ],
                "text_replacements": [replacement(1)],
                "strategy_conflicts": [
                    {
                        "evidence_id": "ev-9",
                        "text": "Official partner",
                        "reason": "conflicts with approved strategy",
                        "action": "kept_flagged_for_review",
                    }
                ],
                "end_card": {"decision": "none", "text": None},
            }
        },
        "N21": {
            "render": {
                "passthrough": False,
                "text_replacements": [
                    {
                        "scene_index": 0,
                        "replacement_index": 0,
                        "text": "Text localizat 1",
                        "start_ms": 100,
                        "end_ms": 1000,
                    }
                ],
            }
        },
    }


def passthrough_like() -> dict[str, Any]:
    return {
        "N03": {"music_present": False, "speech_kinds": {"dialogue": 2}},
        "N15": {
            "edit_rules": {
                "mode": "minimal_change",
                "no_change": True,
                "audio_plan": {"voiceover_required": False, "reason": "Kept."},
                "on_screen_decisions": [decision(1, "keep", "already_target")],
                "text_replacements": [],
                "strategy_conflicts": [],
            }
        },
        "N21": {"render": {"passthrough": True, "text_replacements": []}},
    }


def huge_n15() -> dict[str, Any]:
    outputs = singing_with_replacement()
    rules = outputs["N15"]["edit_rules"]
    rules["on_screen_decisions"] = [
        decision(i, "keep", "kept " + "r" * 400) for i in range(400)
    ]
    rules["text_replacements"] = [replacement(i, scene=i % 3) for i in range(400)]
    rules["strategy_conflicts"] = [
        {"text": "c" * 500, "reason": "z" * 500} for _ in range(400)
    ]
    outputs["N21"]["render"]["text_replacements"] = []
    return outputs


def context_for(outputs: dict[str, Any], node: str = "N21") -> dict[str, Any]:
    context, _ = build_review_context(
        outputs=outputs,
        render_node=node,
        generation_input=GENERATION_INPUT,
        duration_ms=15000,
    )
    return context


def roundtrip(label: str, context: dict[str, Any]) -> dict[str, Any]:
    text = json.dumps(context, ensure_ascii=False)
    try:
        parsed: dict[str, Any] = json.loads(text)
        ok = True
    except json.JSONDecodeError as exc:
        parsed, ok = {}, False
        print(f"    json error: {exc}")
    check(f"{label}: context parses as JSON", ok)
    check(
        f"{label}: context under limit",
        len(text) <= _MAX_CONTEXT_CHARS,
        len(text),
    )
    return dict(parsed)


def dry_run() -> None:
    print("Prompt")
    prompt = FileCampaignGenerationPromptService().load(PROMPT_ID, PROMPT_VERSION)
    check("prompt version is 1.2", prompt.version == "1.2", prompt.version)
    check(
        "prompt treats faithful replacements as kept wording",
        "Faithful replacements" in prompt.content
        and "unapproved claim" not in prompt.content,
    )
    check("prompt id matches", prompt.prompt_id == PROMPT_ID)
    check(
        "prompt defines new categories",
        "unjustified_change" in prompt.content
        and "replacement_defect" in prompt.content,
    )

    print("Scenario: singing kept + text replacement")
    ctx = roundtrip("singing", context_for(singing_with_replacement()))
    scope = ctx["change_scope"]
    check("one intended change with source_text", len(scope["intended_changes"]) == 1)
    check(
        "intended change enriched from N15 (source_text, reason)",
        bool(scope["intended_changes"][0]["source_text"])
        and scope["intended_changes"][0]["reason"] == "price_currency",
        scope["intended_changes"],
    )
    check("two kept items", len(scope["kept_on_purpose"]) == 2)
    check("strategy conflict listed", len(scope["strategy_conflicts"]) == 1)
    check(
        "lyrics/music/speech kinds passed",
        scope["lyrics_present"] is True
        and scope["music_present"] is True
        and scope["speech_kinds"] == {"singing": 6},
    )
    check("voiceover not expected", scope["voiceover_expected"] is False)
    check("nothing trimmed", scope["trimmed"] == [], scope["trimmed"])

    print("Scenario: passthrough-like")
    ctx = roundtrip("passthrough", context_for(passthrough_like()))
    scope = ctx["change_scope"]
    check("no_change flag set", scope["no_change"] is True)
    check("no intended changes", scope["intended_changes"] == [])

    print("Scenario: empty inputs")
    ctx = roundtrip("empty", context_for({}))
    check("empty scope has no changes", ctx["change_scope"]["intended_changes"] == [])
    _, warnings = build_review_context(
        outputs={}, render_node=None, generation_input=None, duration_ms=None
    )
    check("empty inputs warn", any("unavailable" in w for w in warnings), warnings)

    print("Scenario: unjustified change (reviewer reports a card not in plan)")
    outputs = singing_with_replacement()
    ctx = roundtrip("unjustified", context_for(outputs))
    check(
        "end card decision none in context",
        ctx["change_scope"]["end_card"]["decision"] == "none",
    )

    print("Scenario: huge N15 payload")
    ctx = roundtrip("huge", context_for(huge_n15(), node="N24"))
    scope = ctx["change_scope"]
    check("huge: trimmed is recorded", bool(scope["trimmed"]), scope["trimmed"])
    check(
        "huge: lists capped",
        all(
            len(scope[k]) <= 60
            for k in ("intended_changes", "kept_on_purpose", "strategy_conflicts")
        ),
    )
    check("huge: replacements kept", len(scope["intended_changes"]) > 0)

    print("Issue mapping")
    rich = [
        RenderReviewIssue(
            time_ms=1200,
            end_ms=1900,
            severity=severity,
            category=category,
            description=f"{category} sample",
            evidence="seen",
            recommended_action="check",
            confidence=confidence,
        )
        for category in CATEGORIES
        for severity, confidence in SEVERITIES
    ]
    wire_like = WireRenderReview.model_validate(
        {
            "observed_language": "ro",
            "summary": "s",
            "issues": [i.model_dump() for i in rich],
        }
    )
    normalized = normalize_render_review(wire_like, duration_ms=15000)
    check("all categories survive normalization", len(normalized.issues) == len(rich))
    mapped_all = [to_resolver_issue(i) for i in normalized.issues]
    bad: list[str] = []
    for original, mapped in zip(normalized.issues, mapped_all, strict=True):
        tag = f"{original.category}/{original.severity}"
        try:
            model = SemanticReviewIssue.model_validate(mapped)
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{tag}: invalid ({exc})")
            continue
        expected = (
            "source_text_visible"
            if original.category == "replacement_defect"
            else original.category
        )
        if model.severity == "critical":
            bad.append(f"{tag}: critical")
        if model.code != expected:
            bad.append(f"{tag}: code {model.code} != {expected}")
        if model.frame_timestamp_ms != 1200 or model.scene_index is not None:
            bad.append(f"{tag}: timestamp/scene")
    check(
        f"{len(mapped_all)} mapped issues validate, never critical, C4 codes",
        not bad,
        bad,
    )
    print(
        "  mapping: "
        + ", ".join(
            f"{c}->{to_resolver_issue(next(i for i in normalized.issues if i.category == c))['code']}"
            for c in CATEGORIES
        )
    )
    mapped_codes = {m["code"] for m in mapped_all}
    check(
        "replacement_defect code is a N24 fix code",
        "source_text_visible" in REPLACEMENT_FIX_CODES
        and "source_text_visible" in mapped_codes,
    )
    check("unjustified_change code kept", "unjustified_change" in mapped_codes)
    undated = to_resolver_issue(
        RenderReviewIssue(
            severity="minor", category="audio", description="d", confidence=0.5
        )
    )
    check(
        "undated issue validates",
        SemanticReviewIssue.model_validate(undated).frame_timestamp_ms is None,
    )


async def live(video: Path) -> None:
    from app.core.config import settings
    from app.infrastructure.workflows.campaign_generation.media_analysis.gemini_media_service import (
        GeminiMediaAnalysisService,
        MediaAnalysisError,
    )

    key = settings.GEMINI_API_KEY.get_secret_value() if settings.GEMINI_API_KEY else ""
    if not key:
        print("live: GEMINI_API_KEY not configured; blocked.")
        FAILURES.append("live: no Gemini key")
        return
    if not video.is_file():
        print(f"live: fixture not found: {video}")
        FAILURES.append("live: missing fixture")
        return
    prompt = FileCampaignGenerationPromptService().load(PROMPT_ID, PROMPT_VERSION)
    context = context_for(singing_with_replacement())
    service = GeminiMediaAnalysisService(api_key=key, model=settings.GEMINI_MEDIA_MODEL)
    started = time.monotonic()
    try:
        result = await service.analyze_video(
            video_path=video,
            instructions=prompt.content,
            context="Context JSON:\n" + json.dumps(context, ensure_ascii=False),
            response_model=WireRenderReview,
        )
    except MediaAnalysisError as exc:
        print(f"live: blocked at Gemini call: {exc.code}")
        FAILURES.append(f"live: {exc.code}")
        return
    review = normalize_render_review(result.output, duration_ms=None)
    print(
        f"live: model={result.model_version} prompt={prompt.prompt_id}@v{prompt.version} "
        f"elapsed_ms={int((time.monotonic() - started) * 1000)} usage={result.usage.as_dict()}"
    )
    for issue in review.issues:
        mapped = to_resolver_issue(issue)
        SemanticReviewIssue.model_validate(mapped)
        print(
            f"  {mapped['code']}/{mapped['severity']}/{mapped['confidence']} @ {mapped['frame_timestamp_ms']}"
        )
    print(f"  issues={len(review.issues)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--video", type=Path, help="Local MP4 render (live only).")
    args = parser.parse_args()
    if args.live:
        if args.video is None:
            parser.error("--live requires --video <render.mp4>")
        asyncio.run(live(args.video))
    else:
        dry_run()
    if FAILURES:
        print(f"FAILED {len(FAILURES)} check(s): {FAILURES}")
        sys.exit(1)
    print("All checks passed.")


if __name__ == "__main__":
    main()
