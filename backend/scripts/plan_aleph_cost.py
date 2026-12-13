"""Plan the Runway credits an Aleph text erase will cost, without spending any.

    uv run python scripts/plan_aleph_cost.py --source in.mp4 --edl edl.json \
        [--work-dir DIR] [--balance 328]
    uv run python scripts/plan_aleph_cost.py --text-seconds 30   # rough, no EDL

Snaps boxes like the render does (ffmpeg only), then reads the cache in ``<work-dir>/aleph-cache`` (cached chunks are free). Never
imports or builds a Runway client.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
from pathlib import Path

from app.core.config import settings
from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
)
from app.infrastructure.workflows.campaign_generation.media_render.aleph_budget import (
    chunk_credits,
    estimate_aleph_cost,
)
from app.infrastructure.workflows.campaign_generation.media_render.box_snap import (
    snap_replacements,
)
from app.infrastructure.workflows.campaign_generation.media_render.captions import (
    ordered_scenes,
)

CHUNK_SECONDS = 3


def say(text: str, *, end: str = "\n") -> None:
    sys.stdout.write(text + end)


CUT_ALIGNED_SURCHARGE = 0.3


def rough_credits(text_seconds: float, cps: int, min_credits: int) -> tuple[int, int]:
    chunks = max(1, math.ceil(text_seconds / CHUNK_SECONDS))
    per_chunk = max(min_credits, CHUNK_SECONDS * cps)
    by_time = math.ceil(text_seconds * cps * (1 + CUT_ALIGNED_SURCHARGE))
    return chunks, max(by_time, chunks * min_credits, per_chunk)


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path)
    parser.add_argument("--edl", type=Path)
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/aleph-smoke"))
    parser.add_argument("--text-seconds", type=float)
    parser.add_argument(
        "--no-snap",
        action="store_true",
        help="skip box snapping (the render snaps first, so the default matches it)",
    )
    parser.add_argument("--balance", type=int, default=328)
    parser.add_argument("--model", default=settings.RUNWAY_ALEPH_MODEL)
    args = parser.parse_args()
    cps, floor = (
        settings.RUNWAY_CREDITS_PER_SECOND,
        settings.RUNWAY_MIN_CREDITS_PER_TASK,
    )

    if args.text_seconds is not None:
        chunks, credits = rough_credits(args.text_seconds, cps, floor)
        say(
            f"rough: {args.text_seconds:g} s of captions, ~{chunks} chunks, "
            f"~{credits} credits (+30% cut-aligned, {floor} minimum per chunk)"
        )
        fits = credits <= args.balance
        say(f"balance {args.balance}: {'fits' if fits else 'does NOT fit'}")
        return 0
    if args.source is None or args.edl is None:
        parser.error("--source and --edl are required (or use --text-seconds)")

    edl = EditDecisionList.model_validate(json.loads(args.edl.read_text("utf-8")))
    if not args.no_snap:
        edl, _ = await snap_replacements(edl, args.source, [])
    est = await estimate_aleph_cost(
        ordered=ordered_scenes(edl),
        source_path=args.source,
        cache_dir=args.work_dir / "aleph-cache",
        editor_model=args.model,
        credits_per_second=cps,
        min_credits=floor,
    )
    say(f"{'start_ms':>9} {'end_ms':>9} {'billed_s':>8} {'credits':>7}  cache")
    for c in est.chunks:
        credits = chunk_credits(
            c.billed_seconds, credits_per_second=cps, min_credits=floor
        )
        state = "cached" if c.cached else "UNCACHED"
        say(
            f"{c.start_ms:>9} {c.end_ms:>9} {c.billed_seconds:>8} {credits:>7}  "
            f"{state} {c.cache_name}"
        )
    for warning in est.warnings:
        say(f"warning: {warning}")
    cached_n = sum(c.cached for c in est.chunks)
    say(
        f"chunks {len(est.chunks)} (cached {cached_n}, uncached "
        f"{len(est.chunks) - cached_n}); total {est.total_seconds} s"
    )
    say(
        f"uncached: {est.uncached_seconds} s, {est.uncached_credits} credits "
        f"(cached credits saved {est.cached_credits_saved}; worst case with one "
        f"strict retry per uncached chunk {est.worst_case_credits})"
    )
    cap_s = settings.RUNWAY_MAX_SECONDS_PER_RENDER
    verdict = "fits" if est.uncached_credits <= args.balance else "does NOT fit"
    say(f"balance {args.balance}: {verdict}; seconds cap {cap_s}: ", end="")
    say("fits" if est.uncached_seconds <= cap_s else "EXCEEDED")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
