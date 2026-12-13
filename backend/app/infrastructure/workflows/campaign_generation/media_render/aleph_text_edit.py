"""In-place text localization that keeps each video's own typography.

Deterministic media service (AGENTS.md). Per replacement window:

1. **Erase** -- a video-to-video editor (Runway Aleph) removes only the source
   caption. Long windows are split into short chunks at scene cuts (long,
   cut-heavy clips fail provider-side); a failing chunk is split once more.
2. **Re-letter** -- an image model gets ONE source frame as a typography
   reference and draws only the translated caption on chroma green, copying
   the original typeface, colors and outline. The green is keyed out.
3. **Align** -- the lettering is scaled/placed onto the original text block,
   measured from the source-vs-erased difference on that frame.
4. **Time** -- the original caption's per-frame visibility (fades, flashes,
   flicker) is measured in the SOURCE only: the original text pixels of the
   reference frame are compared with every other frame. It drives the opacity
   of the new lettering, and frames without the caption keep source pixels.
5. **Composite** -- only a soft mask around the old and new letters is
   replaced in the source, and only in frames where the caption is on screen; everything else stays the original pixels and the source audio
   is stream-copied.

Any failure leaves that replacement to the compiler's cover-box fallback with
a warning; it never blocks the render. Provider results are cached under the
run work dir, so N24 recompiles are free. Limitation: the lettering follows
the original's position/opacity, not per-letter or moving animations.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from app.infrastructure.ai.prompts.inline import render_inline_prompt
from app.infrastructure.generate_video.probe import probe_media
from app.infrastructure.generate_video.runway_aleph import (
    TextEditError,
    VideoTextEditor,
)
from app.infrastructure.generate_video.text_plate import (
    PLATE_HEIGHT,
    PLATE_KEY_HEX,
    PLATE_WIDTH,
    TextPlateMaker,
)
from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditScene,
    TextReplacement,
)

logger = logging.getLogger(__name__)

SERVICE_VERSION = "aleph-erase-plate-v2"
FPS = 30
MIN_CLIP_MS = 2000  # provider minimum input length
MAX_WINDOW_MS = 30000
CHUNK_TARGET_MS = 3000
CHUNK_MAX_MS = 4500
MERGE_GAP_MS = 400
ENABLE_MARGIN_MS = 120
MAX_LENGTH_DRIFT_MS = 600
SCENE_CUT_THRESHOLD = 0.3
DIFF_THRESHOLD = 40  # luma difference that counts as "original text pixel"
BOX_GROW = 0.12  # search area around the planned box
BAND_PAD_PX = 14
MASK_DILATE_PX = 6  # composite only around the letters, not a rectangle
MASK_BLUR_SIGMA = 2.0
# Original letters = pixels the erase changed in most frames showing the
# caption (the caption is static; background differences are not).
CONSENSUS_LEVEL = 0.8
CONSENSUS_MIN_FRAMES = 6
CONSENSUS_SHARE = 0.6
FFMPEG_TIMEOUT_S = 600.0
CLIP_CRF = 18
ERASE_PROMPT_VERSION = "1.0"
# Visibility: removed-edge density relative to the reference frame. Below LO
# the caption is gone, above HI it is fully on screen.
VIS_LO = 0.2
VIS_HI = 0.55
GATE_DILATE_FRAMES = 2
# Erase check: edge density left in the text area vs the source.
ERASE_MAX_EDGE_RATIO = 0.45
# Per-frame look of the new lettering (translucency, polarity, background
# drift). Measured on the original letter fill (mask eroded to skip the
# outline) and on a ring around the letters, in the source and the erased clip.
LOOK_FILL_ERODE_PX = 2
LOOK_RING_NEAR_PX = 6
LOOK_RING_FAR_PX = 12
LOOK_MIN_SHARE = 0.0005  # mask share below which a measurement is unusable
LOOK_FLIP_MARGIN = 30.0  # source fill darker than its ring by this: dark text
LOOK_MIN_SPAN = 30.0  # |plate - background| needed to solve the opacity
LOOK_MEDIAN_RADIUS = 1  # 3-frame median, reset at cuts
LOOK_CUT_JUMP = 45.0  # ring luma jump between frames that counts as a cut
# Mean luma the soft-mask composite loses against the lettered clip (measured
# on the Beach Please reel: about 5 levels), added back to the target.
LOOK_COMPOSE_LOSS = 4.0
# Letter luma jump that is a real change (flicker), not noise: never smoothed.
LOOK_LEVEL_JUMP = 20.0
LOOK_MATCH_DEADBAND = 2  # ring luma difference left alone
# A frame with no removed caption edges and a dark source (strobe black frame)
# shows no caption: it stays the source, with no lettering and no patch.
LOOK_BLANK_VIS = 0.05
LOOK_BLANK_LUMA = 24.0
LOOK_MAX_GAIN = 1.6
# A caption that is opaque for a good part of its time and never flips (it only
# fades at the ends) keeps the legacy on/off path untouched.
LOOK_GUARD_ALPHA = 0.9
LOOK_GUARD_SHARE = 0.25
BLACK_Y = 16.0  # limited-range black: the lettering gain scales above it

ReplacementKey = tuple[int, int]
_BBOX_RE = re.compile(r"x1:(\d+)\s+x2:(\d+)\s+y1:(\d+)\s+y2:(\d+)")
_PTS_RE = re.compile(r"pts_time:([0-9.]+)")
_YAVG_RE = re.compile(r"lavfi\.signalstats\.YAVG=([0-9.]+)")


@dataclass(frozen=True)
class _Item:
    key: ReplacementKey
    replacement: TextReplacement
    start_ms: int  # source timeline
    end_ms: int


@dataclass
class _Window:
    items: list[_Item]
    start_ms: int = 0
    end_ms: int = 0
    clip_start_ms: int = 0
    clip_end_ms: int = 0

    @property
    def clip_ms(self) -> int:
        return self.clip_end_ms - self.clip_start_ms


@dataclass(frozen=True)
class _Rect:
    x: int
    y: int
    w: int
    h: int

    @property
    def x2(self) -> int:
        return self.x + self.w

    @property
    def y2(self) -> int:
        return self.y + self.h


@dataclass(frozen=True)
class _Look:
    """Per-window-frame look of one lettering layer.

    ``alpha`` / ``alpha_neg`` are the opacity of the normal and the negated
    (dark-on-light) layer and ``gain`` scales the layer's brightness. ``mul``
    (0..1 factor) and ``screen`` (0..1 pull towards white) bring the erased
    band to the source's brightness around the letters.
    """

    band: _Rect
    alpha: list[float]
    alpha_neg: list[float]
    gain: list[float]
    mul: list[float]
    screen: list[float]
    blank: list[bool]


@dataclass
class AlephEditResult:
    edited_source: Path | None = None
    handled: set[ReplacementKey] = field(default_factory=set)
    records: list[dict[str, object]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    billed_seconds: int = 0


# --------------------------------------------------------------------- planning
def erase_prompt(replacements: list[TextReplacement], *, strong: bool = False) -> str:
    texts = [
        " ".join(r.source_text.split()) for r in replacements if r.source_text.strip()
    ]
    target = " and ".join(f'"{t}"' for t in texts) if texts else "the burned-in caption"
    capability = "erase_caption_strict" if strong else "erase_caption"
    return render_inline_prompt(
        f"campaign_generation.n21.{capability}", ERASE_PROMPT_VERSION, target=target
    )


def plan_windows(
    ordered: list[tuple[int, EditScene]], source_ms: int
) -> tuple[list[_Window], list[str]]:
    """Group replacements by source time into windows of 2-30 s."""
    items: list[_Item] = []
    for scene_index, scene in ordered:
        for r_index, rep in enumerate(scene.text_replacements):
            start = scene.source_in_ms + rep.start_ms
            end = min(scene.source_in_ms + rep.end_ms, scene.source_out_ms)
            if end > start:
                items.append(_Item((scene_index, r_index), rep, start, end))
    items.sort(key=lambda item: item.start_ms)
    windows: list[_Window] = []
    for item in items:
        if windows and item.start_ms - windows[-1].end_ms <= MERGE_GAP_MS:
            windows[-1].items.append(item)
            windows[-1].end_ms = max(windows[-1].end_ms, item.end_ms)
        else:
            windows.append(_Window([item], item.start_ms, item.end_ms))
    kept: list[_Window] = []
    warnings: list[str] = []
    for w in windows:
        start, end = w.start_ms, w.end_ms
        if end - start < MIN_CLIP_MS:
            pad = (MIN_CLIP_MS - (end - start) + 1) // 2
            start, end = start - pad, end + pad
            if start < 0:
                end, start = end - start, 0
            if end > source_ms:
                start, end = max(0, start - (end - source_ms)), source_ms
        if end - start < MIN_CLIP_MS or end - start > MAX_WINDOW_MS:
            warnings.append(
                f"Text edit skipped {start}-{end} ms: window must be 2-30 s; "
                "cover-box fallback used."
            )
            continue
        w.clip_start_ms, w.clip_end_ms = start, end
        kept.append(w)
    return kept, warnings


def split_at_cuts(start: int, end: int, cuts: list[int]) -> list[tuple[int, int]]:
    """Chunks of ~CHUNK_TARGET_MS (2 s minimum) whose borders sit on scene cuts."""
    chunks: list[tuple[int, int]] = []
    cursor = start
    while end - cursor > CHUNK_MAX_MS:
        lo, hi = cursor + MIN_CLIP_MS, cursor + CHUNK_MAX_MS
        target = cursor + CHUNK_TARGET_MS
        options = [c for c in cuts if lo <= c <= hi and end - c >= MIN_CLIP_MS]
        border = min(options, key=lambda c: abs(c - target)) if options else target
        if end - border < MIN_CLIP_MS:
            break
        chunks.append((cursor, border))
        cursor = border
    chunks.append((cursor, end))
    return chunks


def _even(value: float) -> int:
    return max(0, int(round(value)) // 2 * 2)


def _plate_pad(width: int, height: int) -> tuple[int, int, int, int]:
    """(padded w, padded h, offset x, offset y) of a 2:3 canvas around the frame."""
    if width * 3 < height * 2:
        pw = _even(height * 2 / 3) + 2
        return pw, height, (pw - width) // 2, 0
    ph = _even(width * 3 / 2) + 2
    return width, ph, 0, (ph - height) // 2


def opacity_curve(removed: list[float], ref: int, active: range) -> list[float]:
    """Per-frame visibility (0..1) of the original caption.

    ``removed`` is the edge density the erase took out of the text area. It is
    independent of the caption's colors and of the background behind it, so it
    follows translucent captions over changing shots, fades and flashes.
    """
    peak = max(removed[ref], 1e-6)
    curve: list[float] = []
    for n, value in enumerate(removed):
        if n not in active:
            curve.append(0.0)
            continue
        level = (value / peak - VIS_LO) / (VIS_HI - VIS_LO)
        curve.append(max(0.0, min(1.0, level)))
    return curve


def gate(curve: list[float]) -> list[float]:
    """1 where the caption (or its fade) is on screen, dilated a few frames."""
    on = [level > 0.02 for level in curve]
    return [
        1.0
        if any(on[max(0, n - GATE_DILATE_FRAMES) : n + GATE_DILATE_FRAMES + 1])
        else 0.0
        for n in range(len(curve))
    ]


def _fill_gaps(values: list[float | None], default: float) -> list[float]:
    """Replace unmeasured frames by the nearest earlier (else later) value."""
    known = [v for v in values if v is not None]
    last = known[0] if known else default
    out: list[float] = []
    for value in values:
        if value is not None:
            last = value
        out.append(last)
    return out


def _median_smooth(values: list[float], breaks: set[int], radius: int) -> list[float]:
    """Running median that never mixes frames across a cut (a break starts a run)."""
    run: list[int] = []
    start = 0
    for n in range(len(values)):
        if n in breaks:
            start = n
        run.append(start)
    out: list[float] = []
    for n, _ in enumerate(values):
        lo, hi = n, n
        while lo > max(0, n - radius) and run[lo - 1] == run[n]:
            lo -= 1
        while hi < min(len(values) - 1, n + radius) and run[hi + 1] == run[n]:
            hi += 1
        part = sorted(values[lo : hi + 1])
        out.append(part[len(part) // 2])
    return out


@dataclass(frozen=True)
class _Samples:
    """Mean luma per window frame, source vs erased clip.

    ``*_fill`` / ``*_ring`` are taken on the original letter fill and on a ring
    around the letters, ``*_mask`` on the whole letter mask (old and new
    letters, dilated) the composite replaces.
    """

    src_fill: list[float]
    src_ring: list[float]
    bg_ring: list[float]
    src_mask: list[float]
    bg_mask: list[float]
    ring_ok: bool


@dataclass(frozen=True)
class _PlateStats:
    """The new lettering over the composite mask: its share and mean luma."""

    share: float  # opacity-weighted share of the mask the letters cover
    luma: float  # mean luma of the letters (opacity-weighted)
    luma_neg: float  # same for the negated (dark-on-light) lettering


def _padded(values: list[float], size: int) -> list[float]:
    pad = values[-1] if values else 0.0
    return [*values[:size], *[pad] * (size - len(values))]


def build_look(
    *,
    curve: list[float],
    band: _Rect,
    samples: _Samples,
    plate: _PlateStats,
    ring_plate: _PlateStats | None,
    cuts: set[int],
) -> _Look | None:
    """Per-frame opacity, polarity, gain and background match of the lettering.

    Solves ``src = bg + alpha * share * (plate - bg)`` on the mean luma of the
    composite mask, with ``bg`` the erased clip brought to the source's
    brightness around the letters. Returns None when the caption is plain
    opaque light text on a steady background: the legacy on/off path is then
    left untouched.
    """
    size = len(curve)
    src_fill = _padded(samples.src_fill, size)
    src_ring = _padded(samples.src_ring, size)
    bg_ring = _padded(samples.bg_ring, size)
    src_mask = _padded(samples.src_mask, size)
    bg_mask = _padded(samples.bg_mask, size)
    # Frames where the source shows no caption at all: the output is the source.
    blank = [
        curve[n] < LOOK_BLANK_VIS and max(src_fill[n], src_mask[n]) < LOOK_BLANK_LUMA
        for n in range(size)
    ]
    on = [level > 0 and not blank[n] for n, level in enumerate(gate(curve))]
    ring_ok = samples.ring_ok
    # Dark text on a light background (white flash frames of a strobing clip).
    flip = [
        ring_ok and on[n] and src_fill[n] < src_ring[n] - LOOK_FLIP_MARGIN
        for n in range(size)
    ]

    # Erased band -> source brightness around the letters: darken by a factor
    # or pull towards white, so no pixel clips (a plain offset would).
    def matched(n: int, want: float) -> tuple[float, float, float]:
        have = bg_ring[n]
        if abs(want - have) < LOOK_MATCH_DEADBAND:
            return 1.0, 0.0, bg_mask[n]
        if want < have:
            factor = round(max(0.0, want) / have * 255) / 255
            return factor, 0.0, bg_mask[n] * factor
        pull = round((1 - (255 - want) / (255 - have)) * 255) / 255
        return 1.0, pull, 255 - (255 - bg_mask[n]) * (1 - pull)

    def solve(wants: list[float]) -> tuple[list[float], list[float], list[float]]:
        mul, screen, bg = [1.0] * size, [0.0] * size, list(bg_mask)
        if ring_ok:
            for n in range(size):
                if on[n]:
                    mul[n], screen[n], bg[n] = matched(n, wants[n])
        return mul, screen, bg

    def levels(bg: list[float]) -> list[float | None]:
        out: list[float | None] = []
        for n in range(size):
            span = (plate.luma_neg if flip[n] else plate.luma) - bg[n]
            if not on[n] or abs(span) < LOOK_MIN_SPAN:
                out.append(None)
                continue
            level = (src_mask[n] + LOOK_COMPOSE_LOSS - bg[n]) / (plate.share * span)
            out.append(max(0.0, min(3.0, level)))
        return out

    mul, screen, bg = solve(src_ring)
    raw = levels(bg)
    if ring_ok and ring_plate is not None:
        # The new letters also cover part of the ring: aim the background at
        # the source ring *after* the letters are drawn over it.
        wants = list(src_ring)
        for n in range(size):
            a = min(1.0, raw[n] or 0.0) * ring_plate.share
            ink = ring_plate.luma_neg if flip[n] else ring_plate.luma
            wants[n] = max(0.0, min(255.0, (src_ring[n] - a * ink) / (1 - a)))
        mul, screen, bg = solve(wants)
        raw = levels(bg)
    seen = sorted(v for v in raw if v is not None)
    if not seen:
        return None
    opaque = sum(1 for v in seen if v >= LOOK_GUARD_ALPHA)
    if not any(flip) and opaque >= LOOK_GUARD_SHARE * len(seen):
        return None
    breaks = {
        n
        for n in range(1, size)
        if n in cuts
        or blank[n]
        or blank[n - 1]
        or flip[n] != flip[n - 1]
        or abs(src_ring[n] - src_ring[n - 1]) > LOOK_CUT_JUMP
        or abs(src_mask[n] - src_mask[n - 1]) > LOOK_LEVEL_JUMP
    }
    level = _median_smooth(_fill_gaps(raw, 1.0), breaks, LOOK_MEDIAN_RADIUS)
    alpha, alpha_neg, gain = [0.0] * size, [0.0] * size, [1.0] * size
    for n in range(size):
        if not on[n]:
            continue
        lp = plate.luma_neg if flip[n] else plate.luma
        opacity = min(1.0, level[n])
        if level[n] > 1.0:
            # Source brighter (or darker) than the plate even when opaque.
            wanted = bg[n] + level[n] * (lp - bg[n])
            scale = (wanted - BLACK_Y) / max(lp - BLACK_Y, 8.0)
            gain[n] = max(0.0, min(LOOK_MAX_GAIN, scale))
        (alpha_neg if flip[n] else alpha)[n] = opacity
    return _Look(
        band=band,
        alpha=alpha,
        alpha_neg=alpha_neg,
        gain=gain,
        mul=mul,
        screen=screen,
        blank=blank,
    )


# ----------------------------------------------------------------------- ffmpeg
def _s(ms: float) -> str:
    return f"{ms / 1000:.3f}"


async def _ff(args: list[str], *, level: str = "error") -> str:
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-v",
        level,
        "-y",
        *args,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(proc.communicate(), FFMPEG_TIMEOUT_S)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        raise TextEditError("ffmpeg_timeout", "FFmpeg timed out.") from None
    text = stderr.decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise TextEditError("ffmpeg_failed", f"FFmpeg failed: {text.strip()[-300:]}")
    return text


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _key(*parts: object) -> str:
    raw = "|".join([SERVICE_VERSION, *(str(p) for p in parts)])
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


async def _scene_cuts(source: Path, start_ms: int, end_ms: int) -> list[int]:
    log = await _ff(
        [
            "-ss",
            _s(start_ms),
            "-t",
            _s(end_ms - start_ms),
            "-i",
            str(source),
            "-an",
            "-vf",
            f"select='gt(scene,{SCENE_CUT_THRESHOLD})',showinfo",
            "-f",
            "null",
            "-",
        ],
        level="info",
    )
    return [start_ms + int(float(m) * 1000) for m in _PTS_RE.findall(log)]


def _bbox(log: str) -> _Rect | None:
    found = _BBOX_RE.findall(log)
    if not found:
        return None
    x1, x2, y1, y2 = (int(v) for v in found[-1])
    if x2 <= x1 or y2 <= y1:
        return None
    return _Rect(x1, y1, x2 - x1 + 1, y2 - y1 + 1)


# --------------------------------------------------------------------- service
class _Context:
    def __init__(
        self,
        *,
        editor: VideoTextEditor,
        plates: TextPlateMaker,
        source: Path,
        source_hash: str,
        width: int,
        height: int,
        job_dir: Path,
        cache_dir: Path,
        max_billed_seconds: int,
        result: AlephEditResult,
    ) -> None:
        self.editor = editor
        self.plates = plates
        self.source = source
        self.source_hash = source_hash
        self.width = width
        self.height = height
        self.job_dir = job_dir
        self.cache_dir = cache_dir
        self.max_billed_seconds = max_billed_seconds
        self.result = result
        self._n = 0

    def tmp(self, suffix: str) -> Path:
        self._n += 1
        return self.job_dir / f"t{self._n:04d}{suffix}"

    # ------------------------------------------------------------- erase
    async def erase_chunk(self, start: int, end: int, prompt: str) -> Path:
        dur = end - start
        cached = self.cache_dir / (
            _key("erase", self.editor.model, self.source_hash, start, end, prompt)
            + ".mp4"
        )
        if cached.exists():
            return cached
        billed = max(2, math.ceil(dur / 1000))
        if self.result.billed_seconds + billed > self.max_billed_seconds:
            raise TextEditError(
                "aleph_budget_exceeded",
                f"{billed}s would exceed the {self.max_billed_seconds}s cap.",
            )
        clip, raw = self.tmp(".mp4"), self.tmp(".mp4")
        await _ff(
            [
                "-ss",
                _s(start),
                "-i",
                str(self.source),
                "-t",
                _s(dur),
                "-an",
                "-vf",
                f"fps={FPS},format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                str(CLIP_CRF),
                "-movflags",
                "+faststart",
                str(clip),
            ]
        )
        await self.editor.edit(clip_path=clip, prompt=prompt, output_path=raw)
        self.result.billed_seconds += billed
        probe = await probe_media(raw, timeout_s=30)
        if probe.video is None or probe.duration_ms is None:
            raise TextEditError("aleph_output_invalid", "No video in output.")
        if abs(probe.duration_ms - dur) > MAX_LENGTH_DRIFT_MS:
            raise TextEditError(
                "aleph_length_mismatch", f"output {probe.duration_ms} ms vs {dur} ms"
            )
        await _ff(
            [
                "-i",
                str(raw),
                "-an",
                "-vf",
                (
                    f"fps={FPS},scale={self.width}:{self.height}:flags=lanczos,"
                    "setsar=1,tpad=stop_mode=clone:stop_duration=1,"
                    f"trim=duration={_s(dur)},setpts=PTS-STARTPTS,format=yuv420p"
                ),
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "14",
                str(cached),
            ]
        )
        return cached

    async def erase_window(self, window: _Window, *, strong: bool = False) -> Path:
        prompt = erase_prompt([i.replacement for i in window.items], strong=strong)
        cuts = await _scene_cuts(self.source, window.clip_start_ms, window.clip_end_ms)
        parts: list[Path] = []
        for start, end in split_at_cuts(window.clip_start_ms, window.clip_end_ms, cuts):
            try:
                parts.append(await self.erase_chunk(start, end, prompt))
            except TextEditError as exc:
                if "internal" not in exc.code or end - start < 2 * MIN_CLIP_MS:
                    raise
                # One more split: provider failures concentrate in hard spans.
                mid = (start + end) // 2
                inner = [
                    c for c in cuts if start + MIN_CLIP_MS <= c <= end - MIN_CLIP_MS
                ]
                if inner:
                    mid = min(inner, key=lambda c: abs(c - mid))
                parts.append(await self.erase_chunk(start, mid, prompt))
                parts.append(await self.erase_chunk(mid, end, prompt))
        listing = self.tmp(".txt")
        listing.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
        erased = self.tmp(".mp4")
        await _ff(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(listing),
                "-c",
                "copy",
                str(erased),
            ]
        )
        return erased

    # ------------------------------------------------------------ measure
    def search_rect(self, rep: TextReplacement) -> _Rect:
        box = rep.box
        gx, gy = box.width * BOX_GROW, box.height * BOX_GROW
        x0 = _even(max(0.0, box.x - gx) * self.width)
        y0 = _even(max(0.0, box.y - gy) * self.height)
        x1 = min(self.width, _even(min(1.0, box.x + box.width + gx) * self.width) + 2)
        y1 = min(
            self.height, _even(min(1.0, box.y + box.height + gy) * self.height) + 2
        )
        return _Rect(x0, y0, max(2, x1 - x0), max(2, y1 - y0))

    def _diff_inputs(self, window: _Window, erased: Path) -> list[str]:
        return [
            "-ss",
            _s(window.clip_start_ms),
            "-t",
            _s(window.clip_ms),
            "-i",
            str(self.source),
            "-i",
            str(erased),
        ]

    def _diff_head(self) -> str:
        return (
            f"[0:v]fps={FPS},scale={self.width}:{self.height},setsar=1,"
            "format=yuv420p[a];[1:v]setsar=1,format=yuv420p[b];"
            "[a][b]blend=all_mode=difference"
        )

    async def removed_edges(
        self, window: _Window, erased: Path, area: _Rect
    ) -> list[float]:
        """Per-frame edge density the erase removed in the area.

        High where the caption was on screen and got erased; low where the
        area only holds kept content (other graphics stay in both inputs).
        """
        stats = self.tmp(".txt")
        crop = f"crop={area.w}:{area.h}:{area.x}:{area.y}"
        edges = "format=gray,edgedetect=low=0.1:high=0.3"
        await _ff(
            [
                *self._diff_inputs(window, erased),
                "-filter_complex",
                (
                    f"[0:v]fps={FPS},scale={self.width}:{self.height},setsar=1,"
                    f"{crop},{edges}[a];[1:v]setsar=1,{crop},{edges}[b];"
                    "[a][b]blend=all_mode=subtract,signalstats,"
                    f"metadata=print:key=lavfi.signalstats.YAVG:file={stats}"
                ),
                "-f",
                "null",
                "-",
            ]
        )
        return [float(v) for v in _YAVG_RE.findall(stats.read_text(encoding="utf-8"))]

    async def visibility(
        self, window: _Window, erased: Path, area: _Rect
    ) -> list[float]:
        stats = self.tmp(".txt")
        await _ff(
            [
                *self._diff_inputs(window, erased),
                "-filter_complex",
                (
                    f"{self._diff_head()},crop={area.w}:{area.h}:{area.x}:{area.y},"
                    "format=gray,signalstats,"
                    f"metadata=print:key=lavfi.signalstats.YAVG:file={stats}"
                ),
                "-f",
                "null",
                "-",
            ]
        )
        return [float(v) for v in _YAVG_RE.findall(stats.read_text(encoding="utf-8"))]

    async def frame_pair(
        self, window: _Window, erased: Path, area: _Rect, frame: int
    ) -> tuple[Path, Path]:
        """Source and erased crops of the text area at one window frame."""
        src_png, er_png = self.tmp(".png"), self.tmp(".png")
        crop = f"crop={area.w}:{area.h}:{area.x}:{area.y}"
        pick = f"trim=start_frame={frame}:end_frame={frame + 1}"
        await _ff(
            [
                *self._diff_inputs(window, erased),
                "-filter_complex",
                (
                    f"[0:v]fps={FPS},scale={self.width}:{self.height},setsar=1,"
                    f"{pick},{crop}[a];[1:v]setsar=1,{pick},{crop}[b]"
                ),
                "-map",
                "[a]",
                "-frames:v",
                "1",
                str(src_png),
                "-map",
                "[b]",
                "-frames:v",
                "1",
                str(er_png),
            ]
        )
        return src_png, er_png

    async def _yavg(self, image: Path, chain: str) -> float:
        stats = self.tmp(".txt")
        await _ff(
            [
                "-i",
                str(image),
                "-vf",
                f"{chain},signalstats,metadata=print:key=lavfi.signalstats.YAVG:"
                f"file={stats}",
                "-f",
                "null",
                "-",
            ]
        )
        found = _YAVG_RE.findall(stats.read_text(encoding="utf-8"))
        return float(found[-1]) if found else 0.0

    async def erase_left_ratio(self, src_png: Path, er_png: Path) -> float:
        """Edge density left after erasing, relative to the source (0..1+)."""
        chain = "format=gray,edgedetect=low=0.1:high=0.3"
        src_edges = await self._yavg(src_png, chain)
        if src_edges <= 0.5:
            return 0.0
        return await self._yavg(er_png, chain) / src_edges

    async def consensus_mask(
        self, window: _Window, erased: Path, area: _Rect, frames: list[int]
    ) -> tuple[Path, _Rect | None]:
        """Text pixels changed by the erase in most caption frames."""
        runs: list[tuple[int, int]] = []
        for n in frames:
            if runs and n == runs[-1][1] + 1:
                runs[-1] = (runs[-1][0], n)
            else:
                runs.append((n, n))
        pick = "+".join(f"between(n,{a},{b})" for a, b in runs)
        mask = self.tmp(".png")
        cutoff = round(255 * CONSENSUS_SHARE)
        log = await _ff(
            [
                *self._diff_inputs(window, erased),
                "-filter_complex",
                (
                    f"{self._diff_head()},crop={area.w}:{area.h}:{area.x}:{area.y},"
                    f"format=gray,lut=y='if(gt(val,{DIFF_THRESHOLD}),255,0)',"
                    f"select='{pick}',tmix=frames={min(len(frames), 1024)},"
                    f"lut=y='if(gte(val,{cutoff}),255,0)',split[m][c];"
                    "[c]bbox=min_val=128[x]"
                ),
                "-map",
                "[m]",
                "-update",
                "1",
                str(mask),
                "-map",
                "[x]",
                "-f",
                "null",
                "-",
            ],
            level="info",
        )
        return mask, _bbox(log)

    async def text_mask(
        self, src_png: Path, er_png: Path
    ) -> tuple[Path, float, _Rect | None]:
        """Original text pixels (255) in the area, their share, and their bbox."""
        mask = self.tmp(".png")
        log = await _ff(
            [
                "-i",
                str(src_png),
                "-i",
                str(er_png),
                "-filter_complex",
                (
                    "[0:v]format=gray[a];[1:v]format=gray[b];"
                    "[a][b]blend=all_mode=difference,"
                    f"lut=y='if(gt(val,{DIFF_THRESHOLD}),255,0)',split[m][c];"
                    "[c]bbox=min_val=128[x]"
                ),
                "-map",
                "[m]",
                "-frames:v",
                "1",
                str(mask),
                "-map",
                "[x]",
                "-f",
                "null",
                "-",
            ],
            level="info",
        )
        share = await self._yavg(mask, "format=gray") / 255.0
        return mask, share, _bbox(log)

    # ------------------------------------------------------------- letter
    async def lettering(self, window: _Window, item: _Item, frame: int) -> Path:
        """Keyed RGBA lettering at source size (cached per text and frame)."""
        rep = item.replacement
        at_ms = window.clip_start_ms + round(frame * 1000 / FPS)
        cached = self.cache_dir / (
            _key(
                "plate",
                self.plates.model,
                self.source_hash,
                at_ms,
                rep.source_text,
                rep.text,
            )
            + ".png"
        )
        if cached.exists():
            return cached
        pw, ph, ox, oy = _plate_pad(self.width, self.height)
        reference, plate = self.tmp(".png"), self.tmp(".png")
        await _ff(
            [
                "-ss",
                _s(at_ms),
                "-i",
                str(self.source),
                "-frames:v",
                "1",
                "-vf",
                (
                    f"scale={self.width}:{self.height},pad={pw}:{ph}:{ox}:{oy}:black,"
                    f"scale={PLATE_WIDTH}:{PLATE_HEIGHT}:flags=lanczos"
                ),
                str(reference),
            ]
        )
        await self.plates.make_plate(
            frame_path=reference,
            source_text=rep.source_text,
            target_text=rep.text,
            output_path=plate,
        )
        await _ff(
            [
                "-i",
                str(plate),
                "-frames:v",
                "1",
                "-vf",
                (
                    f"scale={pw}:{ph}:flags=lanczos,"
                    f"crop={self.width}:{self.height}:{ox}:{oy},"
                    f"colorkey=0x{PLATE_KEY_HEX}:0.32:0.08,despill=type=green,"
                    "format=rgba"
                ),
                str(cached),
            ]
        )
        return cached

    # --------------------------------------------------------------- look
    async def _means(
        self, inputs: list[str], graph: list[str], sinks: list[str]
    ) -> list[list[float]]:
        """Per-frame YAVG of each sink stream of a filter graph."""
        files = [self.tmp(".txt") for _ in sinks]
        stats = [
            f"[{sink}]signalstats,metadata=print:key=lavfi.signalstats.YAVG:"
            f"file={path}[k{n}]"
            for n, (sink, path) in enumerate(zip(sinks, files, strict=True))
        ]
        maps: list[str] = []
        for n in range(len(sinks)):
            maps += ["-map", f"[k{n}]", "-f", "null", "-"]
        await _ff([*inputs, "-filter_complex", ";".join([*graph, *stats]), *maps])
        return [
            [float(v) for v in _YAVG_RE.findall(p.read_text(encoding="utf-8"))]
            for p in files
        ]

    async def look_masks(self, mask: Path) -> tuple[Path, Path, bool]:
        """Letter fill (eroded, no outline) and a ring around the letters."""
        fill, ring = self.tmp(".png"), self.tmp(".png")
        erode = ",".join(["erosion"] * LOOK_FILL_ERODE_PX)
        far = ",".join(["dilation"] * LOOK_RING_FAR_PX)
        near = ",".join(["dilation"] * LOOK_RING_NEAR_PX)
        await _ff(
            [
                "-i",
                str(mask),
                "-filter_complex",
                (
                    "[0:v]format=gray,lut=y='if(gt(val,127),255,0)',split=3[a][b][c];"
                    f"[a]{erode}[f];[b]{far}[d];[c]{near}[n];"
                    "[d][n]blend=all_mode=subtract[r]"
                ),
                "-map",
                "[f]",
                "-frames:v",
                "1",
                "-update",
                "1",
                str(fill),
                "-map",
                "[r]",
                "-frames:v",
                "1",
                "-update",
                "1",
                str(ring),
            ]
        )
        if await self._yavg(fill, "format=gray") / 255.0 < LOOK_MIN_SHARE:
            fill = mask  # thin letters: no interior left after the erosion
        ring_ok = await self._yavg(ring, "format=gray") / 255.0 >= LOOK_MIN_SHARE
        return fill, ring, ring_ok

    async def look_series(
        self,
        window: _Window,
        erased: Path,
        area: _Rect,
        band: _Rect,
        masks: tuple[Path, Path, Path],
    ) -> _Samples:
        """Mean luma per frame on letter fill, ring and mask: source vs erased."""
        fill, ring, letters = masks
        crop = f"crop={area.w}:{area.h}:{area.x}:{area.y}"
        crop_band = f"crop={band.w}:{band.h}:{band.x}:{band.y}"
        loop = ["-loop", "1", "-framerate", str(FPS), "-t", _s(window.clip_ms)]
        inputs = [
            *self._diff_inputs(window, erased),
            *[a for path in masks for a in (*loop, "-i", str(path))],
        ]
        graph = [
            f"[0:v]fps={FPS},scale={self.width}:{self.height},setsar=1,split=2"
            f"[sa][sb];[sa]{crop},format=gray,split=2[s1][s2];"
            f"[sb]{crop_band},format=gray[s3]",
            f"[1:v]fps={FPS},setsar=1,split=2[ea][eb];"
            f"[ea]{crop},format=gray,split=2[e1][e2];"
            f"[eb]{crop_band},format=gray[e3]",
            "[2:v]format=gray,split=2[f1][f2]",
            "[3:v]format=gray,split=2[r1][r2]",
            "[4:v]format=gray,split=2[q1][q2]",
        ]
        pairs = (
            ("s1", "f1"),
            ("e1", "f2"),
            ("s2", "r1"),
            ("e2", "r2"),
            ("s3", "q1"),
            ("e3", "q2"),
        )
        for n, (video, matte) in enumerate(pairs):
            graph.append(f"[{video}][{matte}]blend=all_mode=multiply:shortest=1[p{n}]")
        sums = await self._means(inputs, graph, [f"p{n}" for n in range(6)])
        means = [
            await self._yavg(fill, "format=gray"),
            await self._yavg(ring, "format=gray"),
            await self._yavg(letters, "format=gray"),
        ]
        scale = [means[0], means[0], means[1], means[1], means[2], means[2]]
        scaled = [
            [v * 255.0 / max(m, 1e-6) for v in series]
            for series, m in zip(sums, scale, strict=True)
        ]
        return _Samples(
            src_fill=scaled[0],
            src_ring=scaled[2],
            bg_ring=scaled[3],
            src_mask=scaled[4],
            bg_mask=scaled[5],
            ring_ok=means[1] / 255.0 >= LOOK_MIN_SHARE,
        )

    async def plate_stats(
        self, placed: Path, rect: _Rect, matte: Path
    ) -> _PlateStats | None:
        """Share and mean luma of the new lettering over a mask (rect-sized).

        Luma is measured through the same RGB to video conversion the overlay
        uses, weighted by the lettering's opacity (outline and halo included),
        so it is comparable to the source's mean over the same pixels.
        """
        crop = f"crop={rect.w}:{rect.h}:{rect.x}:{rect.y}"
        mult = "blend=all_mode=multiply:shortest=1"
        stats = await self._means(
            ["-i", str(placed), "-i", str(matte)],
            [
                f"[0:v]format=rgba,{crop},split=3[p1][p2][p3]",
                "[p1]alphaextract,split=3[a1][a2][a3]",
                "[p2]format=yuv420p,format=gray[yp]",
                "[p3]lutrgb=r=negval:g=negval:b=negval,format=yuv420p,format=gray[yn]",
                "[1:v]format=gray,split=4[m1][m2][m3][m4]",
                f"[a1][m1]{mult}[sa]",
                f"[a2][yp]{mult}[ay]",
                f"[ay][m2]{mult}[sy]",
                f"[a3][yn]{mult}[ayn]",
                f"[ayn][m3]{mult}[syn]",
            ],
            ["sa", "sy", "syn", "m4"],
        )
        if not all(stats):
            return None
        alpha, light, light_neg, inside = (series[-1] for series in stats)
        if alpha <= 0.0 or inside <= 0.0:
            return None
        return _PlateStats(
            share=alpha / inside,
            luma=light * 255.0 / alpha,
            luma_neg=light_neg * 255.0 / alpha,
        )

    async def letter_mask(
        self, text_mask: Path, area: _Rect, placed: Path, band: _Rect
    ) -> Path:
        """Band-sized soft mask: original letters + new letters, dilated."""
        out = self.tmp(".png")
        grow = ",".join(["dilation"] * MASK_DILATE_PX)
        await _ff(
            [
                "-i",
                str(text_mask),
                "-i",
                str(placed),
                "-f",
                "lavfi",
                "-i",
                f"color=c=black:s={band.w}x{band.h}",
                "-frames:v",
                "1",
                "-filter_complex",
                (
                    "[0:v]format=yuv420p[o];"
                    f"[2:v]format=yuv420p[bg];[bg][o]overlay={area.x - band.x}:"
                    f"{area.y - band.y},format=gray[m1];"
                    f"[1:v]alphaextract,crop={band.w}:{band.h}:{band.x}:{band.y},"
                    "format=gray[m2];"
                    f"[m1][m2]blend=all_mode=lighten,{grow},"
                    f"gblur=sigma={MASK_BLUR_SIGMA}"
                ),
                str(out),
            ]
        )
        return out

    async def lettering_bbox(self, layer: Path) -> _Rect | None:
        log = await _ff(
            [
                "-i",
                str(layer),
                "-vf",
                "alphaextract,lut=y='if(gt(val,128),255,0)',bbox=min_val=128",
                "-f",
                "null",
                "-",
            ],
            level="info",
        )
        return _bbox(log)

    async def place(self, layer: Path, src: _Rect, target: _Rect) -> tuple[Path, _Rect]:
        """Scale the lettering so its block height matches the original's."""
        scale = target.h / src.h
        if src.w * scale > self.width * 0.96:
            scale = self.width * 0.96 / src.w
        w, h = max(2, _even(src.w * scale)), max(2, _even(src.h * scale))
        cx, cy = target.x + target.w / 2, target.y + target.h / 2
        x = int(min(max(0, cx - w / 2), self.width - w))
        y = int(min(max(0, cy - h / 2), self.height - h))
        placed = self.tmp(".png")
        await _ff(
            [
                "-i",
                str(layer),
                "-f",
                "lavfi",
                "-i",
                f"color=c=black@0.0:s={self.width}x{self.height},format=rgba",
                "-frames:v",
                "1",
                "-filter_complex",
                (
                    f"[0:v]crop={src.w}:{src.h}:{src.x}:{src.y},"
                    f"scale={w}:{h}:flags=lanczos[t];"
                    f"[1:v][t]overlay={x}:{y}:format=auto"
                ),
                str(placed),
            ]
        )
        return placed, _Rect(x, y, w, h)


async def apply_aleph_text_edits(
    *,
    editor: VideoTextEditor | None,
    ordered: list[tuple[int, EditScene]],
    source_path: Path,
    job_dir: Path,
    cache_dir: Path,
    max_billed_seconds: int,
    plates: TextPlateMaker | None = None,
) -> AlephEditResult:
    result = AlephEditResult()
    if editor is None or plates is None:
        return result
    if not any(s.text_replacements for _, s in ordered):
        return result
    probe = await probe_media(source_path, timeout_s=30)
    if probe.video is None or probe.duration_ms is None:
        result.warnings.append("Text edit skipped: source has no measurable video.")
        return result
    windows, plan_warnings = plan_windows(ordered, probe.duration_ms)
    result.warnings.extend(plan_warnings)
    if not windows:
        return result
    cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    ctx = _Context(
        editor=editor,
        plates=plates,
        source=source_path,
        source_hash=await asyncio.to_thread(_file_sha256, source_path),
        width=probe.video.width,
        height=probe.video.height,
        job_dir=job_dir,
        cache_dir=cache_dir,
        max_billed_seconds=max_billed_seconds,
        result=result,
    )
    finished: list[
        tuple[_Window, Path, list[tuple[_Item, _Rect, list[float], Path, bool]]]
    ] = []
    for window in windows:
        where = f"{window.clip_start_ms}-{window.clip_end_ms} ms"
        layers: list[tuple[Path, list[float], _Look | None]] = []
        bands: list[tuple[_Item, _Rect, list[float], Path, bool]] = []
        erased: Path | None = None
        for strong in (False, True):
            layers, bands = [], []
            try:
                erased = await ctx.erase_window(window, strong=strong)
            except TextEditError as exc:
                logger.warning("text erase failed %s: %s", where, exc.code)
                result.warnings.append(
                    f"Text erase {where} failed ({exc.code}: {exc.message}); "
                    "cover-box fallback used."
                )
                erased = None
                break
            incomplete = False
            for item in window.items:
                try:
                    band, layer, curve, letters, look = await _letter_item(
                        ctx, window, erased, item
                    )
                except TextEditError as exc:
                    if exc.code in RETRY_ERASE_CODES and not strong:
                        incomplete = True
                        break
                    logger.warning("text lettering failed %s: %s", where, exc.code)
                    result.warnings.append(
                        f"Text lettering {item.key} failed ({exc.code}: "
                        f"{exc.message}); cover-box fallback used."
                    )
                    continue
                layers.append((layer, curve, look))
                bands.append(
                    (
                        item,
                        band,
                        _composite_gate(curve, look),
                        letters,
                        look is not None,
                    )
                )
            if not incomplete:
                break
            result.warnings.append(
                f"Text erase {where} left the caption visible; retried with a "
                "stricter prompt."
            )
        if erased is None or not bands:
            continue
        try:
            final = await _window_video(ctx, window, erased, layers)
        except TextEditError as exc:
            result.warnings.append(f"Text window {where} failed ({exc.code}).")
            continue
        finished.append((window, final, bands))
        for item, *_ in bands:
            result.handled.add(item.key)
            result.records.append(
                {
                    "scene_index": item.key[0],
                    "replacement_index": item.key[1],
                    "method": "aleph_erase_plate",
                    "model": f"{editor.model}+{plates.model}",
                    "text": item.replacement.text,
                    "source_text": item.replacement.source_text,
                    "start_ms": item.start_ms,
                    "end_ms": item.end_ms,
                    "clip_ms": [window.clip_start_ms, window.clip_end_ms],
                }
            )
    if not finished:
        return result
    try:
        result.edited_source = await _composite(ctx, finished)
    except TextEditError as exc:
        result.warnings.append(
            f"Text composite failed ({exc.code}); cover-box fallback used."
        )
        result.handled.clear()
        result.records.clear()
    return result


RETRY_ERASE_CODES = frozenset({"erase_incomplete", "original_text_not_found"})


async def _letter_item(
    ctx: _Context, window: _Window, erased: Path, item: _Item
) -> tuple[_Rect, Path, list[float], Path, _Look | None]:
    area = ctx.search_rect(item.replacement)
    values = await ctx.removed_edges(window, erased, area)
    if not values:
        raise TextEditError("visibility_unmeasured", "No frames measured.")
    first = max(0, (item.start_ms - window.clip_start_ms) * FPS // 1000)
    last = min(
        len(values), math.ceil((item.end_ms - window.clip_start_ms) * FPS / 1000)
    )
    first = min(first, len(values) - 1)
    active = range(first, max(first + 1, last))
    # Reference frame: most caption edges removed, away from the window edges
    # (cuts and fades sit there).
    inset = len(active) // 10
    core = range(
        active.start + inset, max(active.start + inset + 1, active.stop - inset)
    )
    ref = max(core, key=lambda n: values[n] if n < len(values) else -1.0)
    src_png, er_png = await ctx.frame_pair(window, erased, area, ref)
    left = await ctx.erase_left_ratio(src_png, er_png)
    if left > ERASE_MAX_EDGE_RATIO:
        raise TextEditError(
            "erase_incomplete", f"{left:.0%} of the caption edges remain."
        )
    margin = ENABLE_MARGIN_MS * FPS // 1000
    curve = opacity_curve(
        values, ref, range(max(0, first - margin), min(len(values), last + margin))
    )
    visible = [n for n, level in enumerate(curve) if level >= CONSENSUS_LEVEL]
    if len(visible) >= CONSENSUS_MIN_FRAMES:
        mask, block = await ctx.consensus_mask(window, erased, area, visible)
    else:
        mask, _, block = await ctx.text_mask(src_png, er_png)
    if block is None:
        raise TextEditError("original_text_not_found", "No erased text detected.")
    original = _Rect(area.x + block.x, area.y + block.y, block.w, block.h)
    layer = await ctx.lettering(window, item, ref)
    drawn = await ctx.lettering_bbox(layer)
    if drawn is None:
        raise TextEditError("plate_empty", "Lettering plate has no text.")
    placed, rect = await ctx.place(layer, drawn, original)
    x0 = _even(max(0, min(original.x, rect.x) - BAND_PAD_PX))
    y0 = _even(max(0, min(original.y, rect.y) - BAND_PAD_PX))
    x2 = min(ctx.width, max(original.x2, rect.x2) + BAND_PAD_PX)
    y2 = min(ctx.height, max(original.y2, rect.y2) + BAND_PAD_PX)
    band = _Rect(x0, y0, max(2, _even(x2 - x0)), max(2, _even(y2 - y0)))
    letters = await ctx.letter_mask(mask, area, placed, band)
    look = await _measure_look(
        ctx, window, erased, area, mask, placed, band, letters, curve
    )
    return band, placed, curve, letters, look


def _composite_gate(curve: list[float], look: _Look | None) -> list[float]:
    """Frames where the composite replaces the source: none where it shows no caption."""
    gated = gate(curve)
    if look is None:
        return gated
    return [
        0.0 if off else g for g, off in zip(gated, look.blank, strict=False)
    ] + gated[len(look.blank) :]


def _param_clip(values: list[float], neutral: float) -> bytes:
    """Raw 2x2 yuv420p frames, one per window frame, luma = the 0..1 parameter.

    ``neutral`` (1 for multiply, 0 for screen) leaves a pixel unchanged and is
    also what the chroma planes hold.
    """
    code = round(neutral * 255)
    return b"".join(
        bytes([max(0, min(255, round(v * 255)))] * 4 + [code, code])
        for v in (*values, neutral, neutral, neutral)
    )


async def _measure_look(
    ctx: _Context,
    window: _Window,
    erased: Path,
    area: _Rect,
    mask: Path,
    placed: Path,
    band: _Rect,
    letters: Path,
    curve: list[float],
) -> _Look | None:
    """Per-frame opacity, polarity and background match for one lettering layer.

    A measurement problem never fails the render: the lettering then keeps the
    plain on/off look.
    """
    try:
        plate = await ctx.plate_stats(placed, band, letters)
        if plate is None:
            return None
        fill, ring, _ = await ctx.look_masks(mask)
        ring_plate = await ctx.plate_stats(placed, area, ring)
        samples = await ctx.look_series(
            window, erased, area, band, (fill, ring, letters)
        )
        cuts = {
            round((cut - window.clip_start_ms) * FPS / 1000)
            for cut in await _scene_cuts(
                ctx.source, window.clip_start_ms, window.clip_end_ms
            )
        }
    except (TextEditError, OSError, ValueError, IndexError) as exc:
        logger.warning("text lettering look not measured: %s", exc)
        return None
    look = build_look(
        curve=curve,
        band=band,
        samples=samples,
        plate=plate,
        ring_plate=ring_plate,
        cuts=cuts,
    )
    if look is not None:
        logger.info(
            "lettering look %s-%s ms: plate %.0f/%.0f share %.2f, %d flipped "
            "frames, background match on %d frames",
            window.clip_start_ms,
            window.clip_end_ms,
            plate.luma,
            plate.luma_neg,
            plate.share,
            sum(1 for a in look.alpha_neg if a > 0),
            sum(1 for m, c in zip(look.mul, look.screen, strict=True) if m < 1 or c),
        )
    return look


async def _window_video(
    ctx: _Context,
    window: _Window,
    erased: Path,
    layers: list[tuple[Path, list[float], _Look | None]],
) -> Path:
    """Erased window with each lettering layer at its per-frame look."""
    inputs = ["-i", str(erased)]
    filters: list[str] = []
    current = "0:v"
    dur = _s(window.clip_ms)
    index = 0
    if any(look is not None for _, _, look in layers):
        # The erased chunks join with repeated timestamps; conform them here
        # exactly as the look was measured so frame n of both is the same.
        filters.append(f"[0:v]fps={FPS}[base]")
        current = "base"
    for n, (layer, curve, look) in enumerate(layers, start=1):
        if look is None:
            index += 1
            commands = ctx.tmp(".cmd")
            commands.write_text(
                "".join(
                    f"{i / FPS:.4f} colorchannelmixer@l{n} aa {level:.3f};\n"
                    for i, level in enumerate(curve)
                ),
                encoding="utf-8",
            )
            inputs += [
                "-loop",
                "1",
                "-framerate",
                str(FPS),
                "-t",
                dur,
                "-i",
                str(layer),
            ]
            filters += [
                (
                    f"[{index}:v]format=rgba,sendcmd=f={commands},"
                    f"colorchannelmixer@l{n}=aa=0[l{n}]"
                ),
                f"[{current}][l{n}]overlay=0:0:format=auto:eof_action=pass[o{n}]",
            ]
            current = f"o{n}"
            continue
        b = look.band
        for tag, values, mode, neutral in (
            ("mul", look.mul, "multiply", 1.0),
            ("scr", look.screen, "screen", 0.0),
        ):
            if all(v == neutral for v in values):
                continue
            # Match the erased band to the source around the letters, with a
            # per-frame factor kept in a tiny raw clip (one 2x2 frame each).
            raw = ctx.tmp(".yuv")
            raw.write_bytes(_param_clip(values, neutral))
            inputs += [
                "-f",
                "rawvideo",
                "-pixel_format",
                "yuv420p",
                "-video_size",
                "2x2",
                "-framerate",
                str(FPS),
                "-i",
                str(raw),
            ]
            index += 1
            filters += [
                f"[{current}]split=2[w{n}{tag}][u{n}{tag}]",
                (f"[w{n}{tag}]crop={b.w}:{b.h}:{b.x}:{b.y},format=yuv420p[ba{n}{tag}]"),
                (
                    f"[{index}:v]scale={b.w}:{b.h}:flags=neighbor,"
                    f"format=yuv420p[sh{n}{tag}]"
                ),
                (
                    f"[ba{n}{tag}][sh{n}{tag}]blend=all_mode={mode}:shortest=1"
                    f"[bs{n}{tag}]"
                ),
                f"[u{n}{tag}][bs{n}{tag}]overlay={b.x}:{b.y}:format=yuv420[s{n}{tag}]",
            ]
            current = f"s{n}{tag}"
        variants = [("p", look.alpha, False)]
        if any(look.alpha_neg):
            variants.append(("m", look.alpha_neg, True))
        for tag, alpha, negate in variants:
            index += 1
            name = f"colorchannelmixer@l{n}{tag}"
            commands = ctx.tmp(".cmd")
            commands.write_text(
                "".join(
                    # Just before the frame's timestamp, so rounding never
                    # delays a command by one frame.
                    f"{max(0.0, i / FPS - 0.004):.4f} {name} aa {level:.3f}, "
                    f"{name} rr {g:.3f}, {name} gg {g:.3f}, {name} bb {g:.3f};\n"
                    for i, (level, g) in enumerate(zip(alpha, look.gain, strict=True))
                ),
                encoding="utf-8",
            )
            inputs += [
                "-loop",
                "1",
                "-framerate",
                str(FPS),
                "-t",
                dur,
                "-i",
                str(layer),
            ]
            flip = ",lutrgb=r=negval:g=negval:b=negval" if negate else ""
            filters += [
                (
                    f"[{index}:v]format=rgba{flip},sendcmd=f={commands},"
                    f"{name}=aa=0[l{n}{tag}]"
                ),
                f"[{current}][l{n}{tag}]overlay=0:0:format=auto:eof_action=pass"
                f"[o{n}{tag}]",
            ]
            current = f"o{n}{tag}"
    output = ctx.tmp(".mp4")
    await _ff(
        [
            *inputs,
            "-filter_complex",
            ";".join(filters),
            "-map",
            f"[{current}]",
            "-t",
            dur,
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "14",
            "-pix_fmt",
            "yuv420p",
            str(output),
        ]
    )
    return output


async def _composite(
    ctx: _Context,
    finished: list[
        tuple[_Window, Path, list[tuple[_Item, _Rect, list[float], Path, bool]]]
    ],
) -> Path:
    """Replace only the pixels around each caption's letters in the source."""
    inputs: list[str] = ["-i", str(ctx.source)]
    filters: list[str] = []
    current = "0:v"
    label = 0
    index = 0
    for window, clip, bands in finished:
        index += 1
        clip_index = index
        inputs += ["-i", str(clip)]
        split = [f"c{clip_index}_{k}" for k in range(len(bands))]
        filters.append(
            f"[{clip_index}:v]split={len(bands)}" + "".join(f"[{s}]" for s in split)
        )
        for (item, band, gates, letters, exact), src in zip(bands, split, strict=True):
            index += 1
            inputs += [
                "-loop",
                "1",
                "-framerate",
                str(FPS),
                "-t",
                _s(window.clip_ms),
                "-i",
                str(letters),
            ]
            commands = ctx.tmp(".cmd")
            commands.write_text(
                "".join(
                    # Look windows: just before the frame's timestamp, so
                    # rounding never delays a switch by one frame.
                    f"{max(0.0, i / FPS - (0.004 if exact else 0.0)):.4f} "
                    f"colorchannelmixer@g{label} aa {level:.0f};\n"
                    for i, level in enumerate(gates)
                ),
                encoding="utf-8",
            )
            start = max(window.clip_start_ms, item.start_ms - ENABLE_MARGIN_MS)
            end = min(window.clip_end_ms, item.end_ms + ENABLE_MARGIN_MS)
            filters += [
                (
                    f"[{src}]crop={band.w}:{band.h}:{band.x}:{band.y},"
                    f"format=yuva420p[s{label}]"
                ),
                f"[{index}:v]format=gray[m{label}]",
                (
                    f"[s{label}][m{label}]alphamerge,format=rgba,"
                    f"sendcmd=f={commands},colorchannelmixer@g{label}=aa=0,"
                    f"setpts=PTS-STARTPTS+{_s(window.clip_start_ms)}/TB[b{label}]"
                ),
                (
                    f"[{current}][b{label}]overlay={band.x}:{band.y}:eof_action=pass:"
                    f"enable='between(t,{_s(start)},{_s(end)})'[v{label}]"
                ),
            ]
            current = f"v{label}"
            label += 1
    output = ctx.job_dir / "text-edited-source.mp4"
    await _ff(
        [
            *inputs,
            "-filter_complex",
            ";".join(filters),
            "-map",
            f"[{current}]",
            "-map",
            "0:a?",
            "-c:a",
            "copy",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "14",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output),
        ]
    )
    return output


def clear_cache(cache_dir: Path) -> None:
    shutil.rmtree(cache_dir, ignore_errors=True)
