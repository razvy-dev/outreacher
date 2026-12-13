# ruff: noqa: T201
"""Fast contract check for N03 speech kinds and box_2d boxes (WP1).

Feeds fixed Gemini-shaped wire payloads through ``normalize_transcript_ocr``
(no DB, no network) and asserts contract C1/C1b of
docs/plans/sebi/minimal-change-localization-plan.md:

- sung segments stay in ``speech_segments`` but never reach ``transcript`` /
  ``low_confidence_spans``; ``speech_present`` = any non-singing segment;
- ``speech_kind`` is normalized (case/whitespace) and anything else is
  ``unknown``; old persisted segments without it still validate;
- ``box_2d`` [ymin, xmin, ymax, xmax] 0-1000 converts to x/y/width/height in
  0-1; old x/y/width/height wire objects still validate; invalid boxes drop;
- prompt ``campaign_generation.transcribe_and_ocr`` v1.1 loads.

Usage (from ``backend/``)::

    uv run python scripts/check_n03_speech_kinds.py --dry-run
    uv run python scripts/check_n03_speech_kinds.py --live --video <fixture.mp4>

``--live`` sends one explicit local MP4 to the configured Gemini media model
with prompt v1.1 and prints counts/kinds only (no transcript text). It needs
``GEMINI_API_KEY``. Exit code 1 when any check fails.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService
from app.infrastructure.workflows.campaign_generation.media_analysis.contracts import (
    LYRICS_WARNING,
    SpeechSegment,
    WireTranscriptOcr,
    normalize_transcript_ocr,
)

PROMPT_ID = "campaign_generation.transcribe_and_ocr"
FAILURES: list[str] = []


def check(label: str, condition: bool, detail: Any = "") -> None:
    print(
        f"  [{'ok' if condition else 'FAIL'}] {label}"
        + (f" -> {detail}" if not condition else "")
    )
    if not condition:
        FAILURES.append(label)


def seg(start: int, end: int, text: str, **extra: Any) -> dict[str, Any]:
    return {"start_ms": start, "end_ms": end, "text": text, "confidence": 0.9, **extra}


def box(text: str, **extra: Any) -> dict[str, Any]:
    return {"text": text, "start_ms": 0, "end_ms": 2000, "confidence": 0.9, **extra}


def wire(
    segments: list[dict[str, Any]],
    texts: list[dict[str, Any]] | None = None,
    *,
    speech_present: bool = True,
    music_present: bool = False,
) -> WireTranscriptOcr:
    return WireTranscriptOcr.model_validate(
        {
            "detected_language": "en",
            "speech_present": speech_present,
            "music_present": music_present,
            "speech_segments": segments,
            "on_screen_text": texts or [],
        }
    )


def summary(name: str, w: WireTranscriptOcr, duration_ms: int | None = 10_000) -> Any:
    n = normalize_transcript_ocr(w, duration_ms=duration_ms)
    print(
        f"{name}: segments={len(n.speech_segments)} "
        f"kinds={[s.speech_kind for s in n.speech_segments]} "
        f"transcript={len(n.core.transcript)} low={len(n.core.low_confidence_spans)} "
        f"speech_present={n.speech_present} music_present={n.music_present} "
        f"speech_kinds={n.speech_kinds} lyrics_present={n.lyrics_present} "
        f"boxes={len(n.core.on_screen_text)} dropped={n.dropped_items}"
    )
    return n


def close(a: float, b: float) -> bool:
    return abs(a - b) < 1e-9


def dry_run() -> None:
    # 1. Singing only, model claims speech_present=true.
    n = summary(
        "singing_only",
        wire(
            [
                seg(0, 2000, "Get your tickets", speech_kind="singing"),
                seg(2000, 4000, "la la la", speech_kind="singing", confidence=0.3),
            ],
            music_present=True,
        ),
    )
    check("singing_only: transcript empty", n.core.transcript == [])
    check("singing_only: low_confidence empty", n.core.low_confidence_spans == [])
    check("singing_only: speech_present False", n.speech_present is False)
    check("singing_only: lyrics_present True", n.lyrics_present is True)
    check("singing_only: 2 speech_segments", len(n.speech_segments) == 2)
    check(
        "singing_only: speech_kinds", n.speech_kinds == {"singing": 2}, n.speech_kinds
    )
    check("singing_only: music_present kept", n.music_present is True)
    check("singing_only: lyrics warning", LYRICS_WARNING in n.core.warnings)
    check(
        "singing_only: no 'no valid segments' warning",
        not any("no valid segments" in w for w in n.core.warnings),
    )

    # 2. Mixed: direct-address intro, then song; out of time order on the wire.
    n = summary(
        "mixed",
        wire(
            [
                seg(3000, 6000, "Buy now buy now", speech_kind="singing"),
                seg(0, 2500, "Hi, I'm here tonight", speech_kind="direct_address"),
                seg(
                    6000,
                    7000,
                    "[unintelligible]",
                    speech_kind="Direct_Address",
                    confidence=0.2,
                    unintelligible=True,
                ),
            ],
            music_present=True,
        ),
    )
    check(
        "mixed: speech_segments keep ALL in time order",
        [s.start_ms for s in n.speech_segments] == [0, 3000, 6000],
    )
    check(
        "mixed: transcript = non-singing only",
        [s.start_ms for s in n.core.transcript] == [0, 6000],
    )
    check(
        "mixed: low_confidence non-singing only",
        [s.start_ms for s in n.core.low_confidence_spans] == [6000],
    )
    check("mixed: speech_present True", n.speech_present is True)
    check("mixed: lyrics_present True", n.lyrics_present is True)
    check(
        "mixed: speech_kinds",
        n.speech_kinds == {"direct_address": 2, "singing": 1},
        n.speech_kinds,
    )

    # 3. Dialogue, no music.
    n = summary(
        "dialogue",
        wire(
            [
                seg(0, 1500, "Where's the stage?", speech_kind="dialogue"),
                seg(1500, 3000, "Over there.", speech_kind="dialogue"),
            ]
        ),
    )
    check("dialogue: transcript 2", len(n.core.transcript) == 2)
    check("dialogue: speech_present True", n.speech_present is True)
    check("dialogue: lyrics_present False", n.lyrics_present is False)
    check("dialogue: no lyrics warning", LYRICS_WARNING not in n.core.warnings)

    # 4. Kind normalization.
    n = summary(
        "kind_normalization",
        wire(
            [
                seg(0, 1000, "a"),
                seg(1000, 2000, "b", speech_kind="SINGING "),
                seg(2000, 3000, "c", speech_kind="chorus"),
                seg(3000, 4000, "d", speech_kind=""),
            ]
        ),
    )
    check(
        "kinds: missing/'SINGING '/'chorus'/'' -> unknown/singing/unknown/unknown",
        [s.speech_kind for s in n.speech_segments]
        == ["unknown", "singing", "unknown", "unknown"],
        [s.speech_kind for s in n.speech_segments],
    )
    check("kinds: unknown counts as speech", n.speech_present is True)

    # 5. Old format: no speech_kind, boxes as x/y/width/height (prompt v1.0).
    old = wire(
        [seg(0, 1500, "Salut", language="ro")],
        [box("BEACH, PLEASE!", x=0.9, y=0.1, width=0.4, height=0.1)],
    )
    n = summary("old_format", old)
    check("old: segment kind unknown", n.speech_segments[0].speech_kind == "unknown")
    check("old: transcript kept", len(n.core.transcript) == 1)
    tb = n.core.on_screen_text[0] if n.core.on_screen_text else None
    check(
        "old: TextBox as before (x=0.9, y=0.1, w clamped 0.1, h=0.1)",
        tb is not None
        and close(tb.x, 0.9)
        and close(tb.y, 0.1)
        and close(tb.width, 1.0 - 0.9)
        and close(tb.height, 0.1),
        tb,
    )

    # 6. Old persisted segment payload (no speech_kind) and odd persisted values.
    legacy = {"start_ms": 0, "end_ms": 1000, "text": "x", "confidence": 0.9}
    check(
        "persisted: old segment validates as unknown",
        SpeechSegment.model_validate(legacy).speech_kind == "unknown",
    )
    check(
        "persisted: ' Singing' coerces to singing",
        SpeechSegment.model_validate({**legacy, "speech_kind": " Singing"}).speech_kind
        == "singing",
    )
    check(
        "persisted: 'chorus' coerces to unknown",
        SpeechSegment.model_validate({**legacy, "speech_kind": "chorus"}).speech_kind
        == "unknown",
    )

    # 7. box_2d conversion, preference and drops.
    n = summary(
        "box_2d",
        wire(
            [],
            [
                box("good", box_2d=[600, 100, 680, 900]),
                box("inverted", box_2d=[680, 100, 600, 900]),
                box("three", box_2d=[600, 100, 680]),
                box(
                    "prefers_box_2d",
                    box_2d=[0, 0, 500, 500],
                    x=0.9,
                    y=0.9,
                    width=0.1,
                    height=0.1,
                ),
                box(
                    "fallback",
                    box_2d=[680, 100, 600, 900],
                    x=0.2,
                    y=0.3,
                    width=0.4,
                    height=0.1,
                ),
                box("clamped", box_2d=[-50, 900, 1200, 1100]),
                box("nothing"),
            ],
            speech_present=False,
        ),
    )
    by_text = {b.text: b for b in n.core.on_screen_text}
    good = by_text.get("good")
    check(
        "box_2d [600,100,680,900] -> x=0.1 y=0.6 w=0.8 h=0.08",
        good is not None
        and close(good.x, 0.1)
        and close(good.y, 0.6)
        and abs(good.width - 0.8) < 1e-9
        and abs(good.height - 0.08) < 1e-9,
        good,
    )
    check("box_2d inverted (no fallback) dropped", "inverted" not in by_text)
    check("box_2d three-element (no fallback) dropped", "three" not in by_text)
    check("no box at all dropped", "nothing" not in by_text)
    pref = by_text.get("prefers_box_2d")
    check("valid box_2d wins over x/y", pref is not None and close(pref.x, 0.0))
    fb = by_text.get("fallback")
    check(
        "invalid box_2d falls back to x/y/width/height",
        fb is not None and close(fb.x, 0.2) and close(fb.y, 0.3),
        fb,
    )
    cl = by_text.get("clamped")
    check(
        "box_2d clamped to 0-1000",
        cl is not None
        and close(cl.y, 0.0)
        and close(cl.height, 1.0)
        and close(cl.x, 0.9)
        and abs(cl.width - 0.1) < 1e-9,
        cl,
    )
    check("dropped count = 3", n.dropped_items == 3, n.dropped_items)

    # 8. Prompt v1.1 loads with matching header.
    prompts = FileCampaignGenerationPromptService()
    doc = prompts.load(PROMPT_ID, "1.1")
    check("prompt v1.1 loads", doc.version == "1.1" and "speech_kind" in doc.content)
    check("prompt v1.1 asks for box_2d", "box_2d" in doc.content)
    check("prompt v1.0 still loads", prompts.load(PROMPT_ID, "1.0").version == "1.0")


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
    prompt = FileCampaignGenerationPromptService().load(PROMPT_ID, "1.1")
    service = GeminiMediaAnalysisService(api_key=key, model=settings.GEMINI_MEDIA_MODEL)
    started = time.monotonic()
    try:
        result = await service.analyze_video(
            video_path=video,
            instructions=prompt.content,
            context="Context JSON:\n" + json.dumps({"duration_ms": None}),
            response_model=WireTranscriptOcr,
        )
    except MediaAnalysisError as exc:
        print(f"live: blocked at Gemini call: {exc.code}")
        FAILURES.append(f"live: {exc.code}")
        return
    raw = result.output
    print(
        f"live: model={result.model_version} prompt={prompt.prompt_id}@v{prompt.version} "
        f"elapsed_ms={int((time.monotonic() - started) * 1000)} usage={result.usage.as_dict()}"
    )
    print(
        "  wire: segments_with_kind="
        f"{sum(1 for s in raw.speech_segments if s.speech_kind != 'unknown')}/"
        f"{len(raw.speech_segments)} boxes_with_box_2d="
        f"{sum(1 for t in raw.on_screen_text if t.box_2d)}/{len(raw.on_screen_text)}"
    )
    summary("live", raw, duration_ms=None)


def main() -> None:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--video", type=Path, help="Local MP4 fixture (live only).")
    args = parser.parse_args()
    if args.live:
        if args.video is None:
            parser.error("--live requires --video <fixture.mp4>")
        asyncio.run(live(args.video))
    else:
        dry_run()
    if FAILURES:
        print(f"FAILED {len(FAILURES)} check(s): {FAILURES}")
        sys.exit(1)
    print("All checks passed.")


if __name__ == "__main__":
    main()
