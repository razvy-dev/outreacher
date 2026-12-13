"""Deterministic layout for in-place text replacements (minimal-change edits).

Each ``TextReplacement`` becomes a fully opaque cover box exactly over the
source text region plus the localized text inside it. The fill colour is the
per-channel median of a thin ring of pixels just outside the box in the
(canvas-scaled) source frame at the replacement start, so the patch blends into
the footage; the text is white or black by contrast. Text is wrapped with real
font advances (``font_metrics``) and shrunk down to a legible minimum; only if
it still does not fit is the box grown a little around its centre (kept inside
the canvas). Text never overflows its box.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
    TextReplacement,
)
from app.infrastructure.workflows.campaign_generation.media_render.captions import (
    ordered_scenes,
    scene_duration_ms,
)
from app.infrastructure.workflows.campaign_generation.media_render.font_metrics import (
    FontMetrics,
)

MAX_FONT_PX = 96
MIN_LEGIBLE_FONT_PX = 26  # at 1080 px canvas width
FLOOR_FONT_PX = 20  # last resort when even the grown box cannot hold 26 px text
PAD_X_FRAC = 0.04  # of box width, horizontal inner padding
PAD_Y_FRAC = 0.08  # of box height, vertical inner padding
MIN_PAD_PX = 3
# (width, height) growth factors tried in order: widen first (keeps the cover
# off text above/below), then add height; never more than 1.5x per dimension.
GROW_STEPS: tuple[tuple[float, float], ...] = (
    *((f, 1.0) for f in (1.1, 1.2, 1.3, 1.4, 1.5)),
    *((1.5, f) for f in (1.1, 1.2, 1.3, 1.4, 1.5)),
)
COVER_BLEED_PX = 4  # extra cover on every side of the OCR box (1080 px canvas)
RING_PX = 6  # border ring thickness used for colour sampling
FALLBACK_FILL = (16, 16, 16)
DARK_TEXT_LUMA = 150  # fills brighter than this get black text


@dataclass(frozen=True)
class ReplacementLayout:
    scene_index: int
    replacement_index: int
    text: str
    source_text: str
    x: int
    y: int
    w: int
    h: int
    fill: tuple[int, int, int]
    fill_sampled: bool
    text_color: tuple[int, int, int]
    font_px: int
    line_height_px: int
    lines: list[str]
    start_ms: int  # output timeline
    end_ms: int
    grown: bool = False
    below_legible_min: bool = False
    original_box_px: tuple[int, int, int, int] = (0, 0, 0, 0)
    warnings: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, object]:
        return {
            "scene_index": self.scene_index,
            "replacement_index": self.replacement_index,
            "text": self.text,
            "box_px": [self.x, self.y, self.w, self.h],
            "original_box_px": list(self.original_box_px),
            "fill": "#{:02x}{:02x}{:02x}".format(*self.fill),
            "fill_sampled": self.fill_sampled,
            "text_color": "#{:02x}{:02x}{:02x}".format(*self.text_color),
            "font_px": self.font_px,
            "lines": self.lines,
            "start_ms": self.start_ms,
            "end_ms": self.end_ms,
            "grown": self.grown,
            "below_legible_min": self.below_legible_min,
            "warnings": self.warnings,
        }


def box_px(
    replacement: TextReplacement, canvas_w: int, canvas_h: int, expand: float = 1.0
) -> tuple[int, int, int, int]:
    """Canvas pixel box (x, y, w, h) plus a small bleed, optionally expanded.

    OCR boxes hug the glyphs; ``COVER_BLEED_PX`` on every side hides
    anti-aliasing, glow and descenders that sit just outside them.
    """
    b = replacement.box
    x0 = max(0, round(b.x * canvas_w) - COVER_BLEED_PX)
    y0 = max(0, round(b.y * canvas_h) - COVER_BLEED_PX)
    x1 = min(canvas_w, round((b.x + b.width) * canvas_w) + COVER_BLEED_PX)
    y1 = min(canvas_h, round((b.y + b.height) * canvas_h) + COVER_BLEED_PX)
    return _scaled_box(x0, y0, x1 - x0, y1 - y0, (expand, expand), canvas_w, canvas_h)


def _scaled_box(
    x: int,
    y: int,
    w: int,
    h: int,
    factor: tuple[float, float],
    canvas_w: int,
    canvas_h: int,
) -> tuple[int, int, int, int]:
    nw = min(canvas_w, max(1, round(w * factor[0])))
    nh = min(canvas_h, max(1, round(h * factor[1])))
    nx = round(x + w / 2 - nw / 2)
    ny = round(y + h / 2 - nh / 2)
    nx = max(0, min(nx, canvas_w - nw))
    ny = max(0, min(ny, canvas_h - nh))
    return nx, ny, nw, nh


def wrap_text(
    text: str, metrics: FontMetrics, size_px: int, max_w: float, *, split_words: bool
) -> list[str] | None:
    """Greedy word wrap with real advances; None when a word cannot fit.

    Explicit newlines in ``text`` are kept as forced line breaks.
    """
    lines: list[str] = []
    for paragraph in text.splitlines():
        wrapped = _wrap_paragraph(
            paragraph, metrics, size_px, max_w, split_words=split_words
        )
        if wrapped is None:
            return None
        lines.extend(wrapped)
    return lines or None


def _wrap_paragraph(
    text: str, metrics: FontMetrics, size_px: int, max_w: float, *, split_words: bool
) -> list[str] | None:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}" if current else word
        if metrics.text_width_px(candidate, size_px) <= max_w:
            current = candidate
            continue
        if current:
            lines.append(current)
        if metrics.text_width_px(word, size_px) <= max_w:
            current = word
            continue
        if not split_words:
            return None
        current = ""
        for char in word:
            if metrics.text_width_px(current + char, size_px) <= max_w:
                current += char
            else:
                if not current:
                    return None
                lines.append(current)
                current = char
    if current:
        lines.append(current)
    return lines


def fit_in_box(
    text: str, metrics: FontMetrics, w: int, h: int, *, min_px: int
) -> tuple[int, list[str], int] | None:
    """Largest font size >= min_px whose wrapped block fits inside the padded box."""
    pad_x = max(MIN_PAD_PX, round(w * PAD_X_FRAC))
    pad_y = max(MIN_PAD_PX, round(h * PAD_Y_FRAC))
    inner_w, inner_h = w - 2 * pad_x, h - 2 * pad_y
    if inner_w <= 0 or inner_h <= 0:
        return None
    start = min(MAX_FONT_PX, int(inner_h / metrics.line_height_px(1.0)))
    for size in range(start, min_px - 1, -1):
        lines = wrap_text(
            text, metrics, size, inner_w, split_words=size <= FLOOR_FONT_PX
        )
        if lines is None:
            continue
        line_h = int(metrics.line_height_px(size) + 0.999)
        if line_h * len(lines) <= inner_h:
            return size, lines, line_h
    return None


def sample_fill(
    frame: bytes | None,
    canvas_w: int,
    canvas_h: int,
    box: tuple[int, int, int, int],
) -> tuple[tuple[int, int, int], bool]:
    """Median RGB of a ring just outside ``box`` in an rgb24 canvas frame."""
    if frame is None or len(frame) < canvas_w * canvas_h * 3:
        return FALLBACK_FILL, False
    x, y, w, h = box
    x0, y0 = max(0, x - RING_PX), max(0, y - RING_PX)
    x1, y1 = min(canvas_w, x + w + RING_PX), min(canvas_h, y + h + RING_PX)
    reds: list[int] = []
    greens: list[int] = []
    blues: list[int] = []
    for py in range(y0, y1, 2):
        inside_rows = y <= py < y + h
        for px in range(x0, x1, 2):
            if inside_rows and x <= px < x + w:
                continue
            at = (py * canvas_w + px) * 3
            reds.append(frame[at])
            greens.append(frame[at + 1])
            blues.append(frame[at + 2])
    if not reds:
        return FALLBACK_FILL, False
    mid = len(reds) // 2
    return (
        sorted(reds)[mid],
        sorted(greens)[mid],
        sorted(blues)[mid],
    ), True


def text_color_for(fill: tuple[int, int, int]) -> tuple[int, int, int]:
    luma = 0.2126 * fill[0] + 0.7152 * fill[1] + 0.0722 * fill[2]
    return (0, 0, 0) if luma > DARK_TEXT_LUMA else (255, 255, 255)


def layout_replacement(
    replacement: TextReplacement,
    *,
    scene_index: int,
    replacement_index: int,
    scene_output_start_ms: int,
    scene_duration_ms: int,
    metrics: FontMetrics,
    frame: bytes | None,
    canvas_w: int,
    canvas_h: int,
    expand: float = 1.0,
) -> ReplacementLayout:
    original = box_px(replacement, canvas_w, canvas_h)
    base = box_px(replacement, canvas_w, canvas_h, expand)
    fill, sampled = sample_fill(frame, canvas_w, canvas_h, original)
    warnings: list[str] = []
    if not sampled:
        warnings.append("fill_colour_fallback")
    chosen: tuple[tuple[int, int, int, int], tuple[int, list[str], int]] | None = None
    grown = False
    below_min = False
    fit = fit_in_box(
        replacement.text, metrics, base[2], base[3], min_px=MIN_LEGIBLE_FONT_PX
    )
    if fit is not None:
        chosen = (base, fit)
    else:
        for factor in GROW_STEPS:
            candidate = _scaled_box(*base, factor, canvas_w, canvas_h)
            fit = fit_in_box(
                replacement.text,
                metrics,
                candidate[2],
                candidate[3],
                min_px=MIN_LEGIBLE_FONT_PX,
            )
            if fit is not None:
                chosen, grown = (candidate, fit), True
                warnings.append(f"box_grown_w{factor[0]}_h{factor[1]}")
                break
    if chosen is None:
        candidate = _scaled_box(*base, GROW_STEPS[-1], canvas_w, canvas_h)
        fit = fit_in_box(
            replacement.text, metrics, candidate[2], candidate[3], min_px=FLOOR_FONT_PX
        )
        if fit is None:
            raise ValueError(
                f"text replacement {replacement_index} in scene {scene_index} cannot "
                "fit even at the floor font size in a 1.5x box; shorten the copy"
            )
        chosen, grown, below_min = (candidate, fit), True, True
        warnings.append("font_below_legible_minimum")
    (x, y, w, h), (font_px, lines, line_h) = chosen
    end_ms = min(replacement.end_ms, scene_duration_ms)
    return ReplacementLayout(
        scene_index=scene_index,
        replacement_index=replacement_index,
        text=replacement.text,
        source_text=replacement.source_text,
        x=x,
        y=y,
        w=w,
        h=h,
        fill=fill,
        fill_sampled=sampled,
        text_color=text_color_for(fill),
        font_px=font_px,
        line_height_px=line_h,
        lines=lines,
        start_ms=scene_output_start_ms + replacement.start_ms,
        end_ms=scene_output_start_ms + end_ms,
        grown=grown or expand > 1.0,
        below_legible_min=below_min,
        original_box_px=original,
        warnings=warnings,
    )


MAX_REPLACEMENT_CPS = 25.0


def check_replacements(
    edl: EditDecisionList, metrics: FontMetrics, canvas_w: int, canvas_h: int
) -> tuple[list[tuple[str, str, str]], list[dict[str, object]]]:
    """Timing/fit findings ``(code, severity, message)`` + predicted layouts.

    Uses the same deterministic fitting as the compiler (without a source frame,
    so the fill colour is not predicted).
    """
    findings: list[tuple[str, str, str]] = []
    layouts: list[dict[str, object]] = []
    cursor = 0
    for scene_index, scene in ordered_scenes(edl):
        duration = scene_duration_ms(scene)
        for r_index, replacement in enumerate(scene.text_replacements):
            where = f"scene {scene_index} replacement {r_index}"
            if replacement.start_ms >= duration:
                findings.append(
                    (
                        "text_replacement_out_of_scene",
                        "critical",
                        f"{where} starts at {replacement.start_ms} ms, after the "
                        f"{duration} ms scene ends.",
                    )
                )
                continue
            if replacement.end_ms > duration:
                findings.append(
                    (
                        "text_replacement_clipped",
                        "warning",
                        f"{where} ends at {replacement.end_ms} ms; clipped to the "
                        f"{duration} ms scene.",
                    )
                )
            window_s = (min(replacement.end_ms, duration) - replacement.start_ms) / 1000
            cps = len(replacement.text) / max(window_s, 0.001)
            if cps > MAX_REPLACEMENT_CPS:
                findings.append(
                    (
                        "text_replacement_reading_speed",
                        "warning",
                        f"{where} needs {cps:.0f} chars/s to read in its window.",
                    )
                )
            try:
                layout = layout_replacement(
                    replacement,
                    scene_index=scene_index,
                    replacement_index=r_index,
                    scene_output_start_ms=cursor,
                    scene_duration_ms=duration,
                    metrics=metrics,
                    frame=None,
                    canvas_w=canvas_w,
                    canvas_h=canvas_h,
                )
            except ValueError as exc:
                findings.append(("text_replacement_unfittable", "critical", str(exc)))
                continue
            if layout.grown:
                findings.append(
                    (
                        "text_replacement_box_grown",
                        "warning",
                        f"{where}: localized text needs a box larger than the "
                        "source text region; the cover box is grown slightly.",
                    )
                )
            if layout.below_legible_min:
                findings.append(
                    (
                        "text_replacement_small_font",
                        "warning",
                        f"{where}: text only fits at {layout.font_px} px "
                        f"(< {MIN_LEGIBLE_FONT_PX} px); shorten the copy.",
                    )
                )
            summary = layout.summary()
            summary.pop("fill")
            summary.pop("fill_sampled")
            summary.pop("text_color")
            summary.pop("warnings")
            layouts.append(summary)
        cursor += duration
    return findings, layouts
