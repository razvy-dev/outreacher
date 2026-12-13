"""Pure pre-flight cost estimate for Aleph text erase (no provider access).

Reproduces the chunk plan ``apply_aleph_text_edits`` will request (windows ->
scene-cut aligned chunks -> cache keys) so the caller knows the Runway credits an
render needs before spending any. Chunks that already sit in the cache are free.
"""

from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass, field
from pathlib import Path

from app.infrastructure.generate_video.probe import probe_media
from app.infrastructure.workflows.campaign_generation.artifacts import EditScene
from app.infrastructure.workflows.campaign_generation.media_render.aleph_text_edit import (
    _file_sha256,
    _key,
    _scene_cuts,
    erase_prompt,
    plan_windows,
    split_at_cuts,
)


@dataclass(frozen=True)
class ChunkEstimate:
    start_ms: int
    end_ms: int
    billed_seconds: int
    cached: bool
    cache_name: str


@dataclass
class AlephCostEstimate:
    chunks: list[ChunkEstimate] = field(default_factory=list)
    total_seconds: int = 0
    uncached_seconds: int = 0
    uncached_credits: int = 0
    cached_credits_saved: int = 0
    # Every uncached chunk retried once with the strict prompt (cached strict
    # chunks are free).
    worst_case_credits: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def cached_share(self) -> float:
        if self.total_seconds == 0:
            return 1.0
        return 1.0 - self.uncached_seconds / self.total_seconds


def billed_seconds(start_ms: int, end_ms: int) -> int:
    return max(2, math.ceil((end_ms - start_ms) / 1000))


def chunk_credits(seconds: int, *, credits_per_second: int, min_credits: int) -> int:
    return max(min_credits, seconds * credits_per_second)


async def estimate_aleph_cost(
    *,
    ordered: list[tuple[int, EditScene]],
    source_path: Path,
    cache_dir: Path,
    editor_model: str,
    credits_per_second: int,
    min_credits: int,
) -> AlephCostEstimate:
    """Chunk plan and credits for the normal erase prompt (read-only)."""
    estimate = AlephCostEstimate()
    if not any(s.text_replacements for _, s in ordered):
        return estimate
    probe = await probe_media(source_path, timeout_s=30)
    if probe.video is None or probe.duration_ms is None:
        estimate.warnings.append("source has no measurable video")
        return estimate
    windows, plan_warnings = plan_windows(ordered, probe.duration_ms)
    estimate.warnings.extend(plan_warnings)
    source_hash = await asyncio.to_thread(_file_sha256, source_path)
    for window in windows:
        reps = [i.replacement for i in window.items]
        normal = erase_prompt(reps)
        strict = erase_prompt(reps, strong=True)
        cuts = await _scene_cuts(source_path, window.clip_start_ms, window.clip_end_ms)
        for start, end in split_at_cuts(window.clip_start_ms, window.clip_end_ms, cuts):
            seconds = billed_seconds(start, end)
            credits = chunk_credits(
                seconds, credits_per_second=credits_per_second, min_credits=min_credits
            )

            def name(prompt: str, start: int = start, end: int = end) -> str:
                return (
                    _key("erase", editor_model, source_hash, start, end, prompt)
                    + ".mp4"
                )

            cache_name = name(normal)
            cached = (cache_dir / cache_name).exists()
            estimate.chunks.append(
                ChunkEstimate(start, end, seconds, cached, cache_name)
            )
            estimate.total_seconds += seconds
            if cached:
                estimate.cached_credits_saved += credits
                continue
            estimate.uncached_seconds += seconds
            estimate.uncached_credits += credits
            estimate.worst_case_credits += credits
            if not (cache_dir / name(strict)).exists():
                estimate.worst_case_credits += credits
    return estimate
