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
        tuple[_Window, Path, list[tuple[_Item, _Rect, list[float], Path]]]
    ] = []
    for window in windows:
        where = f"{window.clip_start_ms}-{window.clip_end_ms} ms"
        layers: list[tuple[Path, list[float]]] = []
        bands: list[tuple[_Item, _Rect, list[float], Path]] = []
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
                    band, layer, curve, letters = await _letter_item(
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
                layers.append((layer, curve))
                bands.append((item, band, curve, letters))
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
) -> tuple[_Rect, Path, list[float], Path]:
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
    return band, placed, curve, letters


async def _window_video(
    ctx: _Context,
    window: _Window,
    erased: Path,
    layers: list[tuple[Path, list[float]]],
) -> Path:
    """Erased window with each lettering layer at its per-frame opacity."""
    inputs = ["-i", str(erased)]
    filters: list[str] = []
    current = "0:v"
    dur = _s(window.clip_ms)
    for n, (layer, curve) in enumerate(layers, start=1):
        commands = ctx.tmp(".cmd")
        commands.write_text(
            "".join(
                f"{i / FPS:.4f} colorchannelmixer@l{n} aa {level:.3f};\n"
                for i, level in enumerate(curve)
            ),
            encoding="utf-8",
        )
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", dur, "-i", str(layer)]
        filters += [
            (
                f"[{n}:v]format=rgba,sendcmd=f={commands},"
                f"colorchannelmixer@l{n}=aa=0[l{n}]"
            ),
            f"[{current}][l{n}]overlay=0:0:format=auto:eof_action=pass[o{n}]",
        ]
        current = f"o{n}"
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
    finished: list[tuple[_Window, Path, list[tuple[_Item, _Rect, list[float], Path]]]],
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
        for (item, band, curve, letters), src in zip(bands, split, strict=True):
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
                    f"{i / FPS:.4f} colorchannelmixer@g{label} aa {level:.0f};\n"
                    for i, level in enumerate(gate(curve))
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
