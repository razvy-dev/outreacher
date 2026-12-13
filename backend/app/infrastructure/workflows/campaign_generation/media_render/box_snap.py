"""Deterministic snap of OCR text boxes/windows onto the real text in the frame.

N03 OCR boxes and time windows can be off (Reel 01 poster: ~0.07 too low,
windows ~0.3-0.6 s late/early). Covering a raw box can hide kept text (e.g. a
performer's name) and leave the English visible. Before compiling, every
``TextReplacement`` is refined against the source footage (stdlib only):

1. Decode one grey analysis frame (canvas geometry, 1/4 scale) at the window
   midpoint; build a binary vertical-stroke edge map and its integral image.
2. Group the replacement with the other OCR items (replacements and KEEP
   decisions) that share its time window: they were read from the same frame
   and share its error. Search one common offset (+/-0.10 y, +/-0.05 x) that
   maximises the mean "text band" score of the whole group: edge density inside
   the box minus the density in the bands just above/below it.
3. Refine the replacement alone around that offset (+/-0.015, scale 0.85-1.15)
   without overlapping any KEEP box moved by the same offset.
4. Refine start/end by scanning frames every 100 ms within +/-1 s of each edge
   for presence of the band; clamp to the scene.

Low confidence keeps the original box/window and reports a warning. Every
result (dx, dy, window deltas, scores) is returned for render metadata.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
    NormalizedBox,
    TextReplacement,
)
from app.infrastructure.workflows.campaign_generation.media_render.captions import (
    CANVAS_HEIGHT,
    CANVAS_WIDTH,
    scene_duration_ms,
)

logger = logging.getLogger(__name__)

BOX_SNAP_VERSION = "box-snap-v1"
AN_W = CANVAS_WIDTH // 2  # 540 analysis px (small text needs half res)
AN_H = CANVAS_HEIGHT // 2  # 960 analysis px
EDGE_THRESHOLD = 30  # |dI/dx| on 8-bit grey counted as a stroke edge
SEARCH_DY = 0.10
SEARCH_DX = 0.05
REFINE_D = 0.015
# Width never shrinks; height may tighten onto a single line (the OCR+margin box
# is often taller than the line and would cover kept text below/above). Every
# candidate must pass the never-expose guard.
WIDTH_SCALES = (1.0, 1.15)
HEIGHT_SCALES = (0.5, 0.65, 0.8, 1.0, 1.15)
MAX_GUARD_CHECKS = 25
MIN_DENSITY = 0.04  # edge density inside the snapped box needed to trust it
OFFSET_TIE_RATIO = 1.05  # a group move must beat the raw placement by 5 % ...
OFFSET_TIE_ABS = 0.005  # ... plus this, otherwise the raw placement wins
MIN_GAIN_TO_REFINE = 0.02  # per-box refinement must beat the group offset
WINDOW_SCAN_MS = 1000
WINDOW_STEP_MS = 100
WINDOW_SAFETY_MS = 100  # cover one sample early / late around detected text
PRESENCE_RATIO = 0.35  # band present while score >= this x midpoint score
OVERLAP_TOLERANCE = 0.005
COVERAGE_MIN = 0.98  # a moved box must still hold 98 % of the replaced strokes
SAME_WINDOW_MS = 600  # OCR items whose windows match within this share a frame
FRAME_TIMEOUT_S = 30.0

Box = tuple[float, float, float, float]  # normalized x, y, w, h


@dataclass(frozen=True)
class KeepRegion:
    """An OCR text item the plan keeps (must stay visible). Source-time window."""

    box: Box
    start_ms: int
    end_ms: int
    text: str = ""


@dataclass
class SnapRecord:
    scene_index: int
    replacement_index: int
    applied: bool
    dx: float = 0.0
    dy: float = 0.0
    scale: tuple[float, float] = (1.0, 1.0)
    start_delta_ms: int = 0
    end_delta_ms: int = 0
    score_before: float = 0.0
    score_after: float = 0.0
    box_before: Box = (0.0, 0.0, 0.0, 0.0)
    box_after: Box = (0.0, 0.0, 0.0, 0.0)
    warnings: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {
            "version": BOX_SNAP_VERSION,
            "scene_index": self.scene_index,
            "replacement_index": self.replacement_index,
            "applied": self.applied,
            "dx": round(self.dx, 4),
            "dy": round(self.dy, 4),
            "scale": list(self.scale),
            "start_delta_ms": self.start_delta_ms,
            "end_delta_ms": self.end_delta_ms,
            "score_before": round(self.score_before, 3),
            "score_after": round(self.score_after, 3),
            "box_before": [round(v, 4) for v in self.box_before],
            "box_after": [round(v, 4) for v in self.box_after],
            "warnings": self.warnings,
        }


class EdgeMap:
    """Integral image of binary vertical-stroke edges of one grey frame."""

    def __init__(
        self,
        grey: bytes,
        width: int = AN_W,
        height: int = AN_H,
        rows: tuple[int, int] | None = None,
    ) -> None:
        """``rows`` limits the work to [y0, y1); other rows count as no edges."""
        self.w, self.h = width, height
        stride = width + 1
        integral = [0] * (stride * (height + 1))
        y_lo, y_hi = rows if rows else (0, height)
        y_lo, y_hi = max(0, y_lo), min(height, y_hi)
        for y in range(height):
            if not y_lo <= y < y_hi:
                integral[(y + 1) * stride : (y + 2) * stride] = integral[
                    y * stride : (y + 1) * stride
                ]
                continue
            row = grey[y * width : (y + 1) * width]
            running = 0
            base = (y + 1) * stride
            prev = (y) * stride
            for x in range(width):
                if x + 1 < width and abs(row[x + 1] - row[x]) > EDGE_THRESHOLD:
                    running += 1
                integral[base + x + 1] = integral[prev + x + 1] + running
        self._s = integral
        self._stride = stride

    def density(self, x0: int, y0: int, x1: int, y1: int) -> float:
        x0, x1 = max(0, x0), min(self.w, x1)
        y0, y1 = max(0, y0), min(self.h, y1)
        if x1 <= x0 or y1 <= y0:
            return 0.0
        s, st = self._s, self._stride
        total = s[y1 * st + x1] - s[y0 * st + x1] - s[y1 * st + x0] + s[y0 * st + x0]
        return total / ((x1 - x0) * (y1 - y0))

    def inside(self, box: Box) -> float:
        x, y, w, h = box
        return self.density(
            round(x * self.w),
            round(y * self.h),
            round((x + w) * self.w),
            round((y + h) * self.h),
        )

    def band_score(self, box: Box) -> float:
        """Edge density inside the box minus the denser of the bands above/below."""
        x, y, w, h = box
        x0, x1 = round(x * self.w), round((x + w) * self.w)
        y0, y1 = round(y * self.h), round((y + h) * self.h)
        if x1 - x0 < 2 or y1 - y0 < 1:
            return -1.0
        band = max(2, (y1 - y0) // 2)
        inside = self.density(x0, y0, x1, y1)
        above = self.density(x0, y0 - band, x1, y0)
        below = self.density(x0, y1, x1, y1 + band)
        return inside - max(above, below)


def _shift(
    box: Box, dx: float, dy: float, scale: float = 1.0, scale_h: float | None = None
) -> Box | None:
    x, y, w, h = box
    nw, nh = w * scale, h * (scale if scale_h is None else scale_h)
    nx = x + dx + (w - nw) / 2
    ny = y + dy + (h - nh) / 2
    if nx < 0 or ny < 0 or nx + nw > 1.0 or ny + nh > 1.0:
        return None
    return (nx, ny, nw, nh)


def _overlaps(a: Box, b: Box) -> bool:
    """True overlap beyond OVERLAP_TOLERANCE (touching margins do not count)."""
    t = OVERLAP_TOLERANCE
    return (
        a[0] < b[0] + b[2] - t
        and b[0] < a[0] + a[2] - t
        and a[1] < b[1] + b[3] - t
        and b[1] < a[1] + a[3] - t
    )


def _exposes_text(grey: bytes, raw: Box, cand: Box, keeps: list[Box]) -> bool:
    """True if moving ``raw`` to ``cand`` would leave replaced text uncovered.

    Counts stroke edges in (raw U cand) minus kept-text boxes; the candidate
    must contain at least ``COVERAGE_MIN`` of them.
    """

    def px(box: Box) -> tuple[int, int, int, int]:
        return (
            round(box[0] * AN_W),
            round(box[1] * AN_H),
            round((box[0] + box[2]) * AN_W),
            round((box[1] + box[3]) * AN_H),
        )

    r, c = px(raw), px(cand)
    k = [px(b) for b in keeps]
    x0, y0 = min(r[0], c[0]), min(r[1], c[1])
    x1, y1 = min(AN_W - 1, max(r[2], c[2])), min(AN_H, max(r[3], c[3]))
    union = covered = 0
    for y in range(max(0, y0), y1):
        row = grey[y * AN_W : (y + 1) * AN_W]
        for x in range(max(0, x0), x1):
            in_r = r[0] <= x < r[2] and r[1] <= y < r[3]
            in_c = c[0] <= x < c[2] and c[1] <= y < c[3]
            if not (in_r or in_c):
                continue
            if any(b[0] <= x < b[2] and b[1] <= y < b[3] for b in k):
                continue
            if abs(row[x + 1] - row[x]) > EDGE_THRESHOLD:
                union += 1
                covered += in_c
    return union > 0 and covered < COVERAGE_MIN * union


def _as_box(box: NormalizedBox) -> Box:
    return (box.x, box.y, box.width, box.height)


def keep_regions_from_n15(payload: dict[str, Any] | None) -> list[KeepRegion]:
    """KEEP / kept_flagged_for_review OCR items from N15 ``edit_rules``."""
    rules = (payload or {}).get("edit_rules") or {}
    items = [
        *(rules.get("on_screen_decisions") or []),
        *(rules.get("strategy_conflicts") or []),
    ]
    # A strategy conflict is only a review flag: when the same OCR item is
    # also a "change" decision, it is being replaced, not kept.
    changed = [
        d
        for d in rules.get("on_screen_decisions") or []
        if isinstance(d, dict) and d.get("action") == "change"
    ]
    changed_ids = {d.get("evidence_id") for d in changed if d.get("evidence_id")}
    changed_texts = {str(d.get("source_text") or "")[:80] for d in changed}
    regions: list[KeepRegion] = []
    seen: set[tuple[Box, int, int]] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("action") not in {"keep", "kept_flagged_for_review"}:
            continue
        if item.get("evidence_id") in changed_ids or (
            str(item.get("source_text") or item.get("text") or "")[:80] in changed_texts
        ):
            continue
        raw = item.get("box")
        if not isinstance(raw, dict):
            continue
        try:
            box = (
                float(raw["x"]),
                float(raw["y"]),
                float(raw["width"]),
                float(raw["height"]),
            )
            key = (box, int(item.get("start_ms") or 0), int(item.get("end_ms") or 0))
            if key in seen:
                continue
            seen.add(key)
            regions.append(
                KeepRegion(
                    box=box,
                    start_ms=int(item.get("start_ms") or 0),
                    end_ms=int(item.get("end_ms") or 0),
                    text=str(item.get("source_text") or item.get("text") or "")[:80],
                )
            )
        except KeyError, TypeError, ValueError:
            continue
    return regions


async def _grey_frames(
    source_path: Path, start_ms: int, duration_ms: int, fps: float | None
) -> list[bytes]:
    """Grey analysis frames (canvas geometry at 1/4 scale) from ``start_ms``."""
    vf = (
        f"scale={CANVAS_WIDTH}:{CANVAS_HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={CANVAS_WIDTH}:{CANVAS_HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"scale={AN_W}:{AN_H}:flags=area,format=gray"
    )
    if fps is not None:
        vf = f"fps={fps}," + vf
    args = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-v",
        "error",
        "-ss",
        f"{max(0, start_ms) / 1000:.3f}",
        "-i",
        str(source_path),
    ]
    args += ["-t", f"{duration_ms / 1000:.3f}"] if fps is not None else []
    args += ["-frames:v", "1"] if fps is None else []
    args += ["-vf", vf, "-f", "rawvideo", "pipe:1"]
    try:
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), FRAME_TIMEOUT_S)
    except FileNotFoundError, TimeoutError:
        logger.warning("box snap frame decode failed at %s ms", start_ms)
        return []
    size = AN_W * AN_H
    return [stdout[i : i + size] for i in range(0, len(stdout) - size + 1, size)]


def _search_offset(edges: EdgeMap, group: list[Box]) -> tuple[float, float, float]:
    """Common (dx, dy) maximising the group's mean inside edge density.

    Large kept text in the same frame anchors the offset of small lines. A move
    must clearly beat the raw placement, so correct OCR boxes stay put.
    """

    def score_at(dx: float, dy: float) -> float:
        total = 0.0
        for box in group:
            moved = _shift(box, dx, dy)
            total += edges.inside(moved) if moved else 0.0
        return total / len(group)

    raw = score_at(0.0, 0.0)
    best = (0.0, 0.0, raw)
    ny, nx = round(SEARCH_DY * AN_H), round(SEARCH_DX * AN_W)
    for iy in range(-ny, ny + 1, 2):
        for ix in range(-nx, nx + 1, 2):
            score = score_at(ix / AN_W, iy / AN_H)
            if score > best[2]:
                best = (ix / AN_W, iy / AN_H, score)
    if best[2] <= raw * OFFSET_TIE_RATIO + OFFSET_TIE_ABS:
        return 0.0, 0.0, raw
    return best


async def snap_replacements(
    edl: EditDecisionList,
    source_path: Path,
    keep_regions: list[KeepRegion],
) -> tuple[EditDecisionList, list[SnapRecord]]:
    """Refined copy of ``edl`` plus one record per replacement."""
    if not any(scene.text_replacements for scene in edl.scenes):
        return edl, []
    records: list[SnapRecord] = []
    new_scenes = []
    for scene_index, scene in enumerate(edl.scenes):
        duration = scene_duration_ms(scene)
        new_replacements: list[TextReplacement] = []
        for r_index, rep in enumerate(scene.text_replacements):
            record, refined = await _snap_one(
                scene_index,
                r_index,
                rep,
                scene_in_ms=scene.source_in_ms,
                scene_duration=duration,
                siblings=[
                    other
                    for j, other in enumerate(scene.text_replacements)
                    if j != r_index
                ],
                keep_regions=keep_regions,
                source_path=source_path,
            )
            records.append(record)
            new_replacements.append(refined)
        new_scenes.append(
            scene.model_copy(update={"text_replacements": new_replacements})
        )
    return edl.model_copy(update={"scenes": new_scenes}), records


async def _snap_one(
    scene_index: int,
    r_index: int,
    rep: TextReplacement,
    *,
    scene_in_ms: int,
    scene_duration: int,
    siblings: list[TextReplacement],
    keep_regions: list[KeepRegion],
    source_path: Path,
) -> tuple[SnapRecord, TextReplacement]:
    raw = _as_box(rep.box)
    record = SnapRecord(
        scene_index, r_index, applied=False, box_before=raw, box_after=raw
    )
    end = min(rep.end_ms, scene_duration)
    mid_src = scene_in_ms + (rep.start_ms + end) // 2
    frames = await _grey_frames(source_path, mid_src, 0, None)
    if not frames:
        record.warnings.append("snap_frame_unavailable")
        return record, rep
    rep_src = (scene_in_ms + rep.start_ms, scene_in_ms + end)

    def same_window(start: int, stop: int) -> bool:
        return (
            abs(start - rep_src[0]) <= SAME_WINDOW_MS
            and abs(stop - rep_src[1]) <= SAME_WINDOW_MS
        )

    keeps_here = [
        k.box
        for k in keep_regions
        if k.start_ms <= mid_src < max(k.end_ms, k.start_ms + 1)
    ]
    group = [raw]
    group += [
        _as_box(s.box)
        for s in siblings
        if same_window(scene_in_ms + s.start_ms, scene_in_ms + s.end_ms)
    ]
    group += [k.box for k in keep_regions if same_window(k.start_ms, k.end_ms)]
    lo = min(b[1] for b in group) - SEARCH_DY - 0.05
    hi = max(b[1] + b[3] for b in group) + SEARCH_DY + 0.05
    edges = EdgeMap(frames[0], rows=(int(lo * AN_H), int(hi * AN_H) + 1))
    dx, dy, _ = _search_offset(edges, group)
    moved_keeps = [m for k in keeps_here if (m := _shift(k, dx, dy)) is not None]

    record.score_before = edges.inside(raw)
    joint = _shift(raw, dx, dy) or raw
    if joint != raw and any(_overlaps(joint, k) for k in moved_keeps):
        joint, dx, dy = raw, 0.0, 0.0
        record.warnings.append("snap_group_offset_hits_kept_text")
    # The group offset applies to this box only if it helps this box itself, or
    # if the raw box would sit on kept text once the group is aligned.
    raw_on_kept = any(_overlaps(raw, k) for k in moved_keeps)
    own_gain = edges.inside(joint) > (
        record.score_before * OFFSET_TIE_RATIO + OFFSET_TIE_ABS
    )
    if joint != raw and not (own_gain or raw_on_kept):
        joint, dx, dy = raw, 0.0, 0.0
    grey = frames[0]
    base_band = edges.band_score(joint)
    candidates: list[tuple[float, Box, float, float, float, float]] = []
    rx, ry = round(REFINE_D * AN_W), round(REFINE_D * AN_H)
    # A box that needs no move (raw already on its text, not on kept text) is
    # left exactly as N15 drew it.
    refine = joint != raw or raw_on_kept
    for sx in WIDTH_SCALES if refine else ():
        for sy in HEIGHT_SCALES:
            for iy in range(-ry, ry + 1):
                for ix in range(-rx, rx + 1, 2):
                    cdx, cdy = dx + ix / AN_W, dy + iy / AN_H
                    cand = _shift(raw, cdx, cdy, sx, sy)
                    if cand is None or any(_overlaps(cand, k) for k in moved_keeps):
                        continue
                    score = edges.band_score(cand)
                    if score >= base_band + MIN_GAIN_TO_REFINE:
                        candidates.append((score, cand, sx, sy, cdx, cdy))
    candidates.sort(key=lambda c: -c[0])
    best_box, best_scale, best_dx, best_dy = joint, (1.0, 1.0), dx, dy
    for _, cand, sx, sy, cdx, cdy in candidates[:MAX_GUARD_CHECKS]:
        if not _exposes_text(grey, raw, cand, moved_keeps):
            best_box, best_scale, best_dx, best_dy = cand, (sx, sy), cdx, cdy
            break
    else:
        if joint != raw and _exposes_text(grey, raw, joint, moved_keeps):
            record.warnings.append("snap_would_expose_text_kept_original")
            best_box, best_scale, best_dx, best_dy = raw, (1.0, 1.0), 0.0, 0.0
    best_score = edges.inside(best_box)
    if best_score < MIN_DENSITY:
        record.warnings.append("snap_low_confidence_kept_original")
        record.score_after = record.score_before
        return record, rep
    record.applied = best_box != raw
    record.dx, record.dy, record.scale = best_dx, best_dy, best_scale
    record.box_after, record.score_after = best_box, best_score

    new_start, new_end = await _refine_window(
        source_path,
        best_box,
        reference=best_score,
        scene_in_ms=scene_in_ms,
        scene_duration=scene_duration,
        start=rep.start_ms,
        end=end,
    )
    record.start_delta_ms = new_start - rep.start_ms
    record.end_delta_ms = new_end - rep.end_ms
    if new_start != rep.start_ms or new_end != rep.end_ms:
        record.applied = True
    box = NormalizedBox(
        x=round(best_box[0], 5),
        y=round(best_box[1], 5),
        width=round(min(best_box[2], 1.0 - best_box[0]), 5),
        height=round(min(best_box[3], 1.0 - best_box[1]), 5),
    )
    return record, rep.model_copy(
        update={"box": box, "start_ms": new_start, "end_ms": new_end}
    )


def _inside_density(grey: bytes, box: Box) -> float:
    """Edge density inside one box of a grey analysis frame (no integral image)."""
    x0, x1 = round(box[0] * AN_W), min(AN_W - 1, round((box[0] + box[2]) * AN_W))
    y0, y1 = round(box[1] * AN_H), min(AN_H, round((box[1] + box[3]) * AN_H))
    if x1 <= x0 or y1 <= y0:
        return 0.0
    edges = 0
    for y in range(y0, y1):
        row = grey[y * AN_W : (y + 1) * AN_W]
        edges += sum(
            1 for x in range(x0, x1) if abs(row[x + 1] - row[x]) > EDGE_THRESHOLD
        )
    return edges / ((x1 - x0) * (y1 - y0))


async def _refine_window(
    source_path: Path,
    box: Box,
    *,
    reference: float,
    scene_in_ms: int,
    scene_duration: int,
    start: int,
    end: int,
) -> tuple[int, int]:
    """Scene-relative [start, end) where the text band is actually present."""
    threshold = reference * PRESENCE_RATIO

    async def presence(lo: int, hi: int) -> list[tuple[int, bool]]:
        lo, hi = max(0, lo), min(scene_duration, hi)
        if hi <= lo:
            return []
        frames = await _grey_frames(
            source_path, scene_in_ms + lo, hi - lo, 1000 / WINDOW_STEP_MS
        )
        return [
            (lo + i * WINDOW_STEP_MS, _inside_density(f, box) >= threshold)
            for i, f in enumerate(frames)
        ]

    new_start = start
    head = await presence(start - WINDOW_SCAN_MS, start + WINDOW_SCAN_MS)
    first = next((t for t, ok in head if ok), None)
    if first is not None:
        new_start = first - WINDOW_SAFETY_MS
    new_end = end
    tail = await presence(end - WINDOW_SCAN_MS, end + WINDOW_SCAN_MS)
    last = next((t for t, ok in reversed(tail) if ok), None)
    if last is not None:
        new_end = last + WINDOW_STEP_MS + WINDOW_SAFETY_MS
    if new_start <= WINDOW_SAFETY_MS * 2:
        new_start = 0
    if new_end >= scene_duration - WINDOW_SAFETY_MS * 2:
        new_end = scene_duration
    new_start = max(0, min(new_start, scene_duration - 1))
    new_end = max(new_start + 1, min(new_end, scene_duration))
    return new_start, new_end
