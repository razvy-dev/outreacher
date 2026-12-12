"""Deterministic caption/overlay layout on the EDL output timeline.

Pure functions: no I/O. The same plan is produced by N20 and consumed by the
N21/N24 compiler, so layout (font size, wrapped lines, box) is decided once and
burned exactly as planned. Text width is estimated conservatively from the
pinned DejaVu Sans Bold metrics because no font-measurement library is
installed in the backend image.
"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
    EditScene,
    NormalizedBox,
)
from app.infrastructure.workflows.campaign_generation.nodes.align_audio_and_captions import (
    AudioAlignmentIssue,
)

CAPTION_LAYOUT_VERSION = "caption-layout-v1"
FONT_FILE = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_FAMILY = "DejaVu Sans Bold"
CANVAS_WIDTH = 1080
CANVAS_HEIGHT = 1920
# Average advance of DejaVu Sans Bold glyphs is ~0.58-0.66 em for mixed-case
# Latin/Cyrillic text; 0.64 keeps the estimate on the safe (wider) side.
CHAR_WIDTH_EM = 0.64
LINE_SPACING = 1.22
MIN_FONT_PX = 34
# Keeps text clear of short-form platform UI (top bar, right rail, bottom caption).
DEFAULT_SAFE_ZONE = NormalizedBox(x=0.06, y=0.08, width=0.86, height=0.74)
MAX_READING_SPEED_CPS = 20.0

CueKind = Literal["caption", "overlay", "end_card"]

_BASE_FONT_PX: dict[CueKind, int] = {"caption": 62, "overlay": 66, "end_card": 84}
_DEFAULT_BOX: dict[CueKind, NormalizedBox] = {
    "caption": NormalizedBox(x=0.08, y=0.62, width=0.84, height=0.16),
    "overlay": NormalizedBox(x=0.08, y=0.12, width=0.84, height=0.16),
    "end_card": NormalizedBox(x=0.08, y=0.36, width=0.84, height=0.26),
}


class CaptionStyle(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    font_scale: float = Field(default=1.0, gt=0.3, le=1.5)
    safe_zone_inset: float = Field(default=0.0, ge=0.0, le=0.1)
    max_reading_speed_cps: float = Field(default=MAX_READING_SPEED_CPS, gt=0)


class CaptionCue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    index: int = Field(ge=0)
    kind: CueKind
    scene_index: int = Field(ge=0)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=2000)
    lines: list[str] = Field(min_length=1, max_length=40)
    font_size_px: int = Field(gt=0)
    line_height_px: int = Field(gt=0)
    box: NormalizedBox
    reading_speed_cps: float | None = None
    overflow: bool = False


class CaptionPlan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    layout_version: str = CAPTION_LAYOUT_VERSION
    font_family: str = FONT_FAMILY
    style: CaptionStyle
    safe_zone: NormalizedBox
    output_duration_ms: int = Field(gt=0)
    cues: list[CaptionCue] = Field(default_factory=list, max_length=200)
    issues: list[AudioAlignmentIssue] = Field(default_factory=list, max_length=500)
    warnings: list[str] = Field(default_factory=list, max_length=200)


def scene_duration_ms(scene: EditScene) -> int:
    return scene.source_out_ms - scene.source_in_ms


def ordered_scenes(edl: EditDecisionList) -> list[tuple[int, EditScene]]:
    """Scenes with their original EDL index, in output timeline order."""
    return sorted(enumerate(edl.scenes), key=lambda item: item[1].output_start_ms)


def timeline_problems(edl: EditDecisionList) -> list[str]:
    """Gap/overlap problems; the compiler concatenates scenes back to back."""
    problems: list[str] = []
    cursor = 0
    for index, scene in ordered_scenes(edl):
        if scene.output_start_ms < cursor:
            problems.append(f"scene {index} overlaps the previous output scene")
        elif scene.output_start_ms > cursor:
            problems.append(f"scene {index} leaves a gap on the output timeline")
        cursor = max(cursor, scene.output_start_ms + scene_duration_ms(scene))
    return problems


def output_duration_ms(edl: EditDecisionList) -> int:
    return max(s.output_start_ms + scene_duration_ms(s) for s in edl.scenes)


def _inset(zone: NormalizedBox, inset: float) -> NormalizedBox:
    if inset <= 0:
        return zone
    width = max(0.2, zone.width - 2 * inset)
    height = max(0.2, zone.height - 2 * inset)
    return NormalizedBox(
        x=zone.x + (zone.width - width) / 2,
        y=zone.y + (zone.height - height) / 2,
        width=width,
        height=height,
    )


def clamp_box(box: NormalizedBox, zone: NormalizedBox) -> NormalizedBox:
    """Move/shrink ``box`` so it lies fully inside ``zone``."""
    width = min(box.width, zone.width)
    height = min(box.height, zone.height)
    x = min(max(box.x, zone.x), zone.x + zone.width - width)
    y = min(max(box.y, zone.y), zone.y + zone.height - height)
    return NormalizedBox(
        x=round(x, 4),
        y=round(y, 4),
        width=round(width, 4),
        height=round(height, 4),
    )


def wrap_text(text: str, max_chars: int) -> list[str]:
    """Greedy word wrap; words longer than a line are hard-split."""
    max_chars = max(1, max_chars)
    lines: list[str] = []
    for paragraph in text.replace("\r", "").split("\n"):
        current = ""
        for word in paragraph.split():
            while len(word) > max_chars:
                if current:
                    lines.append(current)
                    current = ""
                lines.append(word[:max_chars])
                word = word[max_chars:]
            if not current:
                current = word
            elif len(current) + 1 + len(word) <= max_chars:
                current = f"{current} {word}"
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines or [text.strip()[:max_chars]]


def fit_text(
    text: str, box: NormalizedBox, base_px: int
) -> tuple[list[str], int, int, bool]:
    """Largest font size (<= base) whose wrapped lines fit the box.

    Returns ``(lines, font_px, line_height_px, overflow)``.
    """
    box_w = box.width * CANVAS_WIDTH * 0.94
    box_h = box.height * CANVAS_HEIGHT
    size = max(base_px, MIN_FONT_PX)
    while True:
        max_chars = max(1, math.floor(box_w / (size * CHAR_WIDTH_EM)))
        lines = wrap_text(text, max_chars)
        line_height = math.ceil(size * LINE_SPACING)
        if len(lines) * line_height <= box_h:
            return lines, size, line_height, False
        if size <= MIN_FONT_PX:
            return lines, size, line_height, True
        size = max(MIN_FONT_PX, size - 2)


def _cue_kind(scene: EditScene) -> CueKind | None:
    if scene.operation == "end_card":
        return "end_card"
    if scene.operation == "caption":
        return "caption"
    if scene.operation == "overlay":
        return "overlay"
    if scene.overlay_text:
        # Text on keep/trim/reorder scenes is burned as a caption.
        return "caption"
    return None


def build_caption_plan(
    edl: EditDecisionList,
    *,
    style: CaptionStyle | None = None,
    safe_zone: NormalizedBox | None = None,
) -> CaptionPlan:
    """Place every scene's caption/overlay/end-card text on the output timeline."""
    style = style or CaptionStyle()
    zone = _inset(safe_zone or DEFAULT_SAFE_ZONE, style.safe_zone_inset)
    total_ms = output_duration_ms(edl)
    issues: list[AudioAlignmentIssue] = [
        AudioAlignmentIssue(
            code="timeline_gap_or_overlap", severity="critical", message=p
        )
        for p in timeline_problems(edl)
    ]
    warnings: list[str] = []
    cues: list[CaptionCue] = []
    for scene_index, scene in ordered_scenes(edl):
        kind = _cue_kind(scene)
        if kind is None:
            continue
        text = (scene.overlay_text or "").strip()
        if kind == "end_card" and not text:
            text = (edl.approved_cta or "").strip()
        if not text:
            if kind in {"caption", "overlay"}:
                issues.append(
                    AudioAlignmentIssue(
                        code="caption_text_missing",
                        severity="critical",
                        message=f"Scene {scene_index} ({scene.operation}) has no text.",
                    )
                )
            else:
                warnings.append(
                    f"End-card scene {scene_index} has no CTA text; rendered without text."
                )
            continue
        requested = scene.overlay_box or _DEFAULT_BOX[kind]
        box = clamp_box(requested, zone)
        if box != requested:
            warnings.append(
                f"Scene {scene_index} text box was moved inside the safe zone."
            )
        base_px = round(_BASE_FONT_PX[kind] * style.font_scale)
        lines, font_px, line_height, overflow = fit_text(text, box, base_px)
        start = scene.output_start_ms
        end = start + scene_duration_ms(scene)
        seconds = (end - start) / 1000
        cps = round(len(text) / seconds, 2) if seconds > 0 else None
        if overflow:
            issues.append(
                AudioAlignmentIssue(
                    code="caption_overflow",
                    severity="warning",
                    message=(
                        f"Scene {scene_index} text does not fit its box at "
                        f"{MIN_FONT_PX}px; {len(lines)} lines exceed the box height."
                    ),
                )
            )
        if kind != "end_card" and cps is not None and cps > style.max_reading_speed_cps:
            issues.append(
                AudioAlignmentIssue(
                    code="reading_speed_too_fast",
                    severity="warning",
                    message=(
                        f"Scene {scene_index} caption needs {cps} chars/s "
                        f"(limit {style.max_reading_speed_cps})."
                    ),
                )
            )
        if end > total_ms:
            issues.append(
                AudioAlignmentIssue(
                    code="subtitle_interval_out_of_bounds",
                    severity="critical",
                    message=f"Scene {scene_index} cue ends after the output timeline.",
                )
            )
        cues.append(
            CaptionCue(
                index=len(cues),
                kind=kind,
                scene_index=scene_index,
                start_ms=start,
                end_ms=end,
                text=text,
                lines=lines,
                font_size_px=font_px,
                line_height_px=line_height,
                box=box,
                reading_speed_cps=cps,
                overflow=overflow,
            )
        )
    previous_end = 0
    for cue in sorted(cues, key=lambda item: item.start_ms):
        if cue.start_ms < previous_end:
            issues.append(
                AudioAlignmentIssue(
                    code="caption_timing_overlap",
                    severity="critical",
                    message=f"Cue {cue.index} overlaps the previous cue.",
                )
            )
        previous_end = max(previous_end, cue.end_ms)
    return CaptionPlan(
        style=style,
        safe_zone=zone,
        output_duration_ms=total_ms,
        cues=cues,
        issues=issues,
        warnings=warnings,
    )
