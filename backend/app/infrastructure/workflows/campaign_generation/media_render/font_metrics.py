"""Real glyph metrics for the pinned render font, read straight from the TTF.

No font library (Pillow/fontTools) is installed in the backend image, so this
module parses the few TrueType tables needed for deterministic text fitting:
``head`` (units per em), ``hhea`` (ascent/descent, metric count), ``hmtx``
(advance widths) and ``cmap`` (format 4/12 Unicode mapping). Kerning is
ignored, which only over-estimates line width (safe for fitting).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class FontMetrics:
    units_per_em: int
    ascent: int
    descent: int  # negative, font units
    advances: tuple[int, ...]  # by glyph id
    cmap: dict[int, int]  # code point -> glyph id

    def advance(self, char: str) -> int:
        glyph = self.cmap.get(ord(char), 0)
        if glyph == 0:
            # Missing glyph: assume a full em so fitting stays conservative.
            return self.units_per_em
        return self.advances[min(glyph, len(self.advances) - 1)]

    def text_width_px(self, text: str, size_px: float) -> float:
        return sum(self.advance(c) for c in text) * size_px / self.units_per_em

    def line_height_px(self, size_px: float) -> float:
        return (self.ascent - self.descent) * size_px / self.units_per_em


def _tables(data: bytes) -> dict[str, tuple[int, int]]:
    (num_tables,) = struct.unpack_from(">H", data, 4)
    tables: dict[str, tuple[int, int]] = {}
    for i in range(num_tables):
        tag, _, offset, length = struct.unpack_from(">4sIII", data, 12 + 16 * i)
        tables[tag.decode("latin-1")] = (offset, length)
    return tables


def _cmap(data: bytes, offset: int) -> dict[int, int]:
    (_, count) = struct.unpack_from(">HH", data, offset)
    best: tuple[int, int] | None = None  # (format, subtable offset)
    for i in range(count):
        platform, encoding, sub = struct.unpack_from(">HHI", data, offset + 4 + 8 * i)
        if (platform, encoding) not in {(3, 1), (3, 10), (0, 3), (0, 4)}:
            continue
        (fmt,) = struct.unpack_from(">H", data, offset + sub)
        if fmt in {4, 12} and (best is None or fmt > best[0]):
            best = (fmt, offset + sub)
    if best is None:
        raise ValueError("font has no Unicode cmap (format 4/12)")
    fmt, base = best
    mapping: dict[int, int] = {}
    if fmt == 12:
        (n_groups,) = struct.unpack_from(">I", data, base + 12)
        for g in range(n_groups):
            start, end, glyph = struct.unpack_from(">III", data, base + 16 + 12 * g)
            for code in range(start, end + 1):
                mapping[code] = glyph + code - start
        return mapping
    (seg_x2,) = struct.unpack_from(">H", data, base + 6)
    segs = seg_x2 // 2
    ends_at = base + 14
    starts_at = ends_at + seg_x2 + 2
    deltas_at = starts_at + seg_x2
    ranges_at = deltas_at + seg_x2
    for s in range(segs):
        (end,) = struct.unpack_from(">H", data, ends_at + 2 * s)
        (start,) = struct.unpack_from(">H", data, starts_at + 2 * s)
        (delta,) = struct.unpack_from(">h", data, deltas_at + 2 * s)
        (range_offset,) = struct.unpack_from(">H", data, ranges_at + 2 * s)
        for code in range(start, end + 1):
            if code == 0xFFFF:
                continue
            if range_offset == 0:
                glyph = (code + delta) & 0xFFFF
            else:
                at = ranges_at + 2 * s + range_offset + 2 * (code - start)
                (glyph,) = struct.unpack_from(">H", data, at)
                if glyph:
                    glyph = (glyph + delta) & 0xFFFF
            if glyph:
                mapping[code] = glyph
    return mapping


@lru_cache(maxsize=4)
def load_font_metrics(path: str) -> FontMetrics:
    data = Path(path).read_bytes()
    tables = _tables(data)
    head = tables["head"][0]
    (units_per_em,) = struct.unpack_from(">H", data, head + 18)
    hhea = tables["hhea"][0]
    ascent, descent = struct.unpack_from(">hh", data, hhea + 4)
    (n_metrics,) = struct.unpack_from(">H", data, hhea + 34)
    hmtx = tables["hmtx"][0]
    advances = tuple(
        struct.unpack_from(">H", data, hmtx + 4 * i)[0] for i in range(n_metrics)
    )
    return FontMetrics(
        units_per_em=units_per_em,
        ascent=ascent,
        descent=descent,
        advances=advances,
        cmap=_cmap(data, tables["cmap"][0]),
    )
