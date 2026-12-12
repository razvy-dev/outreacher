"""Deterministic N15 post-processing applied after the model's edit brief.

The model proposes scenes, trims and captions; these rules make the result safe
to render regardless of what the model returned:

* strategy conflicts - source on-screen text that contradicts the approved
  strategy (unannounced artists/line-up, unapproved discounts, unsupported
  superlatives, unresolved claims) is trimmed out while the edit stays at least
  ``min_output_ms`` long, and must be covered by a caption otherwise;
* caption readability - every caption is shown >= ``MIN_CAPTION_MS`` and read at
  <= ``MAX_CAPTION_CPS`` (shortened at a clause boundary, moved to a longer
  neighbouring scene, or dropped - never shipped over the limit);
* caption placement - a caption box covers the burned-in source-language text of
  its scene when that text lies inside the safe zone; anything left visible is
  reported as leakage for N23/N24.

Every decision is recorded as a short human-readable note.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from app.infrastructure.workflows.campaign_generation.artifacts import NormalizedBox
from app.infrastructure.workflows.campaign_generation.creative.timing import (
    MIN_CAPTION_MS,
    MIN_OUTPUT_MS,
    VOICEOVER_FILL,
    caption_cps,
    caption_fits,
    max_caption_chars,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_video_edit import (
    SourceScene,
)

MIN_SEGMENT_MS = 500
END_CARD_MS = 2500
MIN_END_CARD_MS = 1500
# Caption boxes: at least the default caption band height (two lines at the
# render's base size), at most what one caption can plausibly cover.
COVER_MARGIN = 0.015
MIN_CAPTION_BOX_HEIGHT = 0.12
MAX_COVER_HEIGHT = 0.24
MIN_END_CARD_BOX_HEIGHT = 0.2
_EDGE_EPS = 0.005


# --------------------------------------------------------------------- geometry
def _floor4(value: float) -> float:
    return math.floor(value * 10_000) / 10_000


def _ceil4(value: float) -> float:
    return math.ceil(value * 10_000) / 10_000


def box_from_edges(x0: float, y0: float, x1: float, y1: float) -> NormalizedBox:
    # Pull edges 1e-4 inward so float sums never land outside the zone.
    left, top = _ceil4(x0 + 1e-4), _ceil4(y0 + 1e-4)
    right, bottom = _floor4(x1 - 1e-4), _floor4(y1 - 1e-4)
    return NormalizedBox(
        x=left, y=top, width=round(right - left, 4), height=round(bottom - top, 4)
    )


def box_inside(box: NormalizedBox, zone: NormalizedBox) -> bool:
    return (
        box.x >= zone.x
        and box.y >= zone.y
        and box.x + box.width <= zone.x + zone.width + 1e-9
        and box.y + box.height <= zone.y + zone.height + 1e-9
    )


def default_caption_box(zone: NormalizedBox) -> NormalizedBox:
    """Lower band of the safe zone (keeps captions clear of platform UI)."""
    height = min(MIN_CAPTION_BOX_HEIGHT, zone.height / 3)
    return box_from_edges(
        zone.x + 0.02,
        zone.y + zone.height - height - 0.02,
        zone.x + zone.width - 0.02,
        zone.y + zone.height - 0.02,
    )


def top_caption_box(zone: NormalizedBox) -> NormalizedBox:
    height = min(MIN_CAPTION_BOX_HEIGHT, zone.height / 3)
    return box_from_edges(
        zone.x + 0.02, zone.y + 0.02, zone.x + zone.width - 0.02, zone.y + 0.02 + height
    )


def end_card_box(zone: NormalizedBox) -> NormalizedBox:
    height = min(MIN_END_CARD_BOX_HEIGHT, zone.height / 2)
    top = zone.y + (zone.height - height) / 2
    return box_from_edges(zone.x + 0.03, top, zone.x + zone.width - 0.03, top + height)


def _edges(box: dict[str, float] | NormalizedBox) -> tuple[float, float, float, float]:
    if isinstance(box, NormalizedBox):
        return box.x, box.y, box.x + box.width, box.y + box.height
    return box["x"], box["y"], box["x"] + box["width"], box["y"] + box["height"]


def boxes_intersect(a: dict[str, float] | NormalizedBox, b: NormalizedBox) -> bool:
    ax0, ay0, ax1, ay1 = _edges(a)
    bx0, by0, bx1, by1 = _edges(b)
    return ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1


def cover_box(
    zone: NormalizedBox,
    boxes: list[dict[str, float]],
    *,
    min_height: float = MIN_CAPTION_BOX_HEIGHT,
) -> tuple[NormalizedBox | None, str | None]:
    """A text box (full safe-zone width) hiding every given OCR box, or a reason."""
    if not boxes:
        return None, "nothing_to_cover"
    ux0 = min(_edges(b)[0] for b in boxes)
    uy0 = min(_edges(b)[1] for b in boxes)
    ux1 = max(_edges(b)[2] for b in boxes)
    uy1 = max(_edges(b)[3] for b in boxes)
    zx0, zy0 = zone.x, zone.y
    zx1, zy1 = zone.x + zone.width, zone.y + zone.height
    if (
        ux0 < zx0 - _EDGE_EPS
        or uy0 < zy0 - _EDGE_EPS
        or ux1 > zx1 + _EDGE_EPS
        or uy1 > zy1 + _EDGE_EPS
    ):
        return None, "outside_safe_zone"
    height = max(uy1 - uy0 + 2 * COVER_MARGIN, min(min_height, zone.height))
    if height > max(MAX_COVER_HEIGHT, min_height):
        return None, "too_large_to_cover"
    x0, x1 = min(zx0 + 0.02, ux0 - COVER_MARGIN), max(zx1 - 0.02, ux1 + COVER_MARGIN)
    centre = (uy0 + uy1) / 2
    y0, y1 = centre - height / 2, centre + height / 2
    if y0 < zy0:
        y0, y1 = zy0, y1 + (zy0 - y0)
    if y1 > zy1:
        y0, y1 = y0 - (y1 - zy1), zy1
    return box_from_edges(max(x0, zx0), max(y0, zy0), min(x1, zx1), min(y1, zy1)), None


_MIN_BOX_WIDTH = 0.3
_MIN_BOX_HEIGHT = 0.06
_GAP = 0.005


def clear_box(
    box: NormalizedBox,
    *,
    keep: list[dict[str, float]],
    avoid: list[dict[str, Any]],
) -> tuple[NormalizedBox, list[dict[str, Any]]]:
    """Pull box edges back so the (opaque) caption box does not clip burned-in text
    it is not meant to cover, while still containing every ``keep`` box.

    Returns the adjusted box and the ``avoid`` items it still overlaps.
    """
    kx0 = min((_edges(b)[0] for b in keep), default=math.inf)
    ky0 = min((_edges(b)[1] for b in keep), default=math.inf)
    kx1 = max((_edges(b)[2] for b in keep), default=-math.inf)
    ky1 = max((_edges(b)[3] for b in keep), default=-math.inf)
    x0, y0, x1, y1 = _edges(box)
    blocked: list[dict[str, Any]] = []
    for item in avoid:
        other = item.get("box")
        if not other or not boxes_intersect(other, box_from_edges(x0, y0, x1, y1)):
            continue
        ox0, oy0, ox1, oy1 = _edges(other)
        options = [
            (x0, y0, ox0 - _GAP, y1),  # pull the right edge in
            (ox1 + _GAP, y0, x1, y1),  # pull the left edge in
            (x0, y0, x1, oy0 - _GAP),  # pull the bottom edge up
            (x0, oy1 + _GAP, x1, y1),  # push the top edge down
        ]
        valid = [
            (a, b, c, d)
            for a, b, c, d in options
            if c - a >= _MIN_BOX_WIDTH
            and d - b >= _MIN_BOX_HEIGHT
            and a <= kx0 + _EDGE_EPS
            and b <= ky0 + _EDGE_EPS
            and c >= kx1 - _EDGE_EPS
            and d >= ky1 - _EDGE_EPS
        ]
        if not valid:
            blocked.append(item)
            continue
        x0, y0, x1, y1 = max(valid, key=lambda e: (e[2] - e[0]) * (e[3] - e[1]))
    return box_from_edges(x0, y0, x1, y1), blocked


# ------------------------------------------------------------------ text helpers
def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(stripped.casefold().replace("’", "'").split())


def quote(text: str, limit: int = 60) -> str:
    text = " ".join(text.split())
    return f'"{text[:limit]}…"' if len(text) > limit else f'"{text}"'


_CLAUSE_SPLIT = re.compile(r"(?<=[,;:.!?…])\s+|\s+[–—-]\s+")


def shorten_caption(text: str, max_chars: int) -> str | None:
    """Longest prefix of whole clauses that fits ``max_chars`` (never mid-clause)."""
    clauses = [c for c in _CLAUSE_SPLIT.split(text.strip()) if c]
    best: str | None = None
    for count in range(1, len(clauses)):
        candidate = " ".join(clauses[:count]).rstrip(",;:–—- ")
        if len(candidate) <= max_chars and len(candidate) >= 8:
            best = candidate
    return best


# --------------------------------------------------------- strategy conflicts
_RESTRICTIVE = re.compile(
    r"\b(nu|not|no|never|don'?t|do not|fara|without|avoid|evita|unannounced|"
    r"neanuntat\w*|neconfirmat\w*|unconfirmed|tba|tbc|to be announced|"
    r"nerezolvat\w*|unresolved|unsupported|nesustinut\w*|forbidden|interzis\w*|"
    r"не|без|nicht|kein\w*|ohne)\b"
)
_TOPICS: dict[str, tuple[re.Pattern[str], re.Pattern[str]]] = {
    "line-up/artists not announced": (
        re.compile(
            r"line[\s-]?up|artist|artis|headliner|performer|interpret|"
            r"изпълнител|лайнъп|kunstler|kuenstler"
        ),
        re.compile(
            r"line[\s-]?up|headlin|artist announcement|artists? (announced|reveal)|"
            r"announc\w* artist|special guests?|live on stage|featuring|\bfeat\.|"
            r"anunt\w* artist|artisti confirmati|cap de afis|изпълнители|лайнъп"
        ),
    ),
    "unapproved discount/price promise": (
        re.compile(r"reduc|discount|sale\b|promo|\brate\b|installment|отстъпк|rabatt"),
        re.compile(
            r"\d+\s?%|discount|reducer\w*|\bsale\b|promo\w*|\boff\b|отстъпк\w*|rabatt"
        ),
    ),
    "unsupported superlative": (
        re.compile(r"cel mai mare|biggest|largest|\bmajor\b|\bbest\b|#1|numarul 1"),
        re.compile(r"cel mai mare|biggest|largest|\bbest\b|#1|numarul 1|nr\.? ?1\b"),
    ),
}
_LINEUP = "line-up/artists not announced"
_NOT_A_NAME = re.compile(
    r"\d|www|http|\.[a-z]{2,4}\b|@|#|ticket|bilet|now\b|acum|buy|get |cumpar|"
    r"official|oficial|announcement|anunt"
)
_QUOTED = re.compile(r"[\"“„«]([^\"”«»]{3,80})[\"”»]")


@dataclass(frozen=True)
class StrategyTextRules:
    brand_constraints: list[str] = field(default_factory=list)
    unresolved_claims: list[str] = field(default_factory=list)
    scene_instructions: list[str] = field(default_factory=list)
    # Approved strategy prose (hook, positioning, offer): names found here are
    # brand/product terms, never "unannounced artists".
    approved_text: str = ""
    model_flagged_ids: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Conflict:
    evidence_id: str
    text: str
    start_ms: int
    end_ms: int
    box: dict[str, float] | None
    reason: str

    def report(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "text": self.text[:120],
            "start_ms": self.start_ms,
            "end_ms": self.end_ms,
            "box": self.box,
            "reason": self.reason,
        }


def active_topics(rules: StrategyTextRules) -> list[str]:
    restrictive = [
        normalize(t)
        for t in [*rules.brand_constraints, *rules.scene_instructions]
        if _RESTRICTIVE.search(normalize(t))
    ] + [normalize(t) for t in rules.unresolved_claims]
    return [
        topic
        for topic, (trigger, _) in _TOPICS.items()
        if any(trigger.search(text) for text in restrictive)
    ]


def _overlap(a0: int, a1: int, b0: int, b1: int) -> int:
    return max(0, min(a1, b1) - max(a0, b0))


def _co_timed(a: dict[str, Any], b: dict[str, Any]) -> bool:
    union = int(max(a["end_ms"], b["end_ms"]) - min(a["start_ms"], b["start_ms"]))
    shared = _overlap(a["start_ms"], a["end_ms"], b["start_ms"], b["end_ms"])
    return union > 0 and shared / union >= 0.6


def _name_like(text: str, approved: str) -> bool:
    norm = normalize(text)
    words = norm.split()
    return (
        1 <= len(words) <= 4
        and len(norm) >= 4
        and not _NOT_A_NAME.search(norm)
        and not any(p.search(norm) for _, p in _TOPICS.values())
        and norm.strip(",.!?") not in approved
    )


def detect_strategy_conflicts(
    on_screen: list[dict[str, Any]], rules: StrategyTextRules
) -> list[Conflict]:
    """Source on-screen text items that contradict the approved strategy."""
    topics = active_topics(rules)
    approved = normalize(rules.approved_text)
    phrases: list[str] = []
    for claim in rules.unresolved_claims:
        for quoted in _QUOTED.findall(claim):
            phrases += [normalize(p) for p in quoted.split("/") if len(p.strip()) >= 4]
    found: dict[str, str] = {}
    for item in on_screen:
        norm = normalize(item["text"])
        for topic in topics:
            if _TOPICS[topic][1].search(norm):
                found.setdefault(item["evidence_id"], topic)
        for phrase in phrases:
            if phrase in norm:
                found.setdefault(
                    item["evidence_id"], f"repeats unresolved claim {quote(phrase)}"
                )
    if _LINEUP in topics:
        # Names shown together with a line-up/artist announcement are artist
        # names; any other on-screen text repeating them is off-strategy too.
        names: list[tuple[str, str]] = []
        announcements = [i for i in on_screen if found.get(i["evidence_id"]) == _LINEUP]
        for item in on_screen:
            if item["evidence_id"] in found or not _name_like(item["text"], approved):
                continue
            if any(_co_timed(item, a) for a in announcements):
                found[item["evidence_id"]] = (
                    "artist name in a line-up announcement (line-up not announced)"
                )
                names.append((normalize(item["text"]).strip(",.!?"), item["text"]))
        for item in on_screen:
            if item["evidence_id"] in found:
                continue
            norm = normalize(item["text"])
            for name, original in names:
                if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", norm):
                    found[item["evidence_id"]] = (
                        f"names {quote(original, 40)} (line-up not announced)"
                    )
                    break
    for item in on_screen:
        if item["evidence_id"] not in rules.model_flagged_ids:
            continue
        if item["evidence_id"] in found:
            found[item["evidence_id"]] += "; also flagged by the edit model"
        else:
            found[item["evidence_id"]] = "flagged by the edit model as off-strategy"
    by_id = {item["evidence_id"]: item for item in on_screen}
    return [
        Conflict(
            evidence_id=eid,
            text=by_id[eid]["text"],
            start_ms=by_id[eid]["start_ms"],
            end_ms=by_id[eid]["end_ms"],
            box=by_id[eid].get("box"),
            reason=reason.replace(
                _LINEUP, "line-up/artist announcement (line-up not announced)"
            ),
        )
        for eid, reason in found.items()
    ]


# --------------------------------------------------------------------- segments
@dataclass
class Segment:
    scene: SourceScene
    start: int
    end: int
    caption: str | None
    mute: bool
    evidence: list[str]
    rationale: str
    box: NormalizedBox | None = None
    covers: list[str] = field(default_factory=list)

    @property
    def duration(self) -> int:
        return self.end - self.start


@dataclass
class RuleLog:
    notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    leakage: dict[str, dict[str, Any]] = field(default_factory=dict)

    def leak(
        self, item: dict[str, Any], scene_index: int, reason: str, conflict: bool
    ) -> None:
        entry = self.leakage.setdefault(
            item["evidence_id"],
            {
                "evidence_id": item["evidence_id"],
                "text": item["text"][:120],
                "box": item.get("box"),
                "reason": reason,
                "strategy_conflict": conflict,
                "output_scene_indexes": [],
            },
        )
        if scene_index not in entry["output_scene_indexes"]:
            entry["output_scene_indexes"].append(scene_index)


def total_ms(segments: list[Segment], end_card_ms: int = END_CARD_MS) -> int:
    return sum(s.duration for s in segments) + end_card_ms


def subtract_span(segments: list[Segment], start: int, end: int) -> list[Segment]:
    """Remove the source span [start, end) from every segment of the edit."""
    result: list[Segment] = []
    for seg in segments:
        if _overlap(seg.start, seg.end, start, end) == 0:
            result.append(seg)
            continue
        pieces = [
            (a, b)
            for a, b in (
                (seg.start, min(seg.end, start)),
                (max(seg.start, end), seg.end),
            )
            if b - a >= MIN_SEGMENT_MS
        ]
        longest = max(pieces, key=lambda p: p[1] - p[0]) if pieces else None
        for a, b in pieces:
            result.append(
                Segment(
                    seg.scene,
                    a,
                    b,
                    seg.caption if (a, b) == longest else None,
                    seg.mute,
                    list(seg.evidence),
                    seg.rationale,
                )
            )
    return result


def apply_conflicts(
    segments: list[Segment],
    conflicts: list[Conflict],
    *,
    min_output_ms: int,
    log: RuleLog,
) -> tuple[list[Segment], list[tuple[int, int]], list[Conflict]]:
    """Trim off-strategy frames out; keep (and require covering) what cannot go."""
    spans: dict[tuple[int, int], list[Conflict]] = {}
    for conflict in conflicts:
        spans.setdefault((conflict.start_ms, conflict.end_ms), []).append(conflict)
    excluded: list[tuple[int, int]] = []
    cover: list[Conflict] = []
    for (start, end), group in sorted(
        spans.items(), key=lambda kv: kv[0][1] - kv[0][0]
    ):
        texts = ", ".join(quote(c.text, 40) for c in group[:3])
        reason = group[0].reason
        touched = sorted(
            {s.scene.scene_id for s in segments if _overlap(s.start, s.end, start, end)}
        )
        trimmed = subtract_span(segments, start, end)
        if trimmed and total_ms(trimmed) >= min_output_ms:
            excluded.append((start, end))
            log.notes.append(
                f"Cut source {start}-{end} ms"
                + (f" ({', '.join(touched)})" if touched else " (already left out)")
                + f" from the edit and the end card: on-screen {texts} contradicts "
                f"the approved strategy ({reason})."
            )
            for c in group:
                log.conflicts.append({**c.report(), "action": "trimmed"})
            segments = trimmed
            continue
        cover.extend(group)
        if touched:
            log.notes.append(
                f"Off-strategy on-screen {texts} ({reason}) spans source {start}-{end} "
                f"ms; cutting it would leave the edit under {min_output_ms} ms, so it "
                "is hidden under an opaque localized caption box on every kept scene."
            )
        for c in group:
            log.conflicts.append({**c.report(), "action": "cover"})
    return segments, excluded, cover


def _clean_ranges(
    scene: SourceScene, excluded: list[tuple[int, int]]
) -> list[tuple[int, int]]:
    ranges = [(scene.source_start_ms, scene.source_end_ms)]
    for start, end in excluded:
        next_ranges: list[tuple[int, int]] = []
        for a, b in ranges:
            if _overlap(a, b, start, end) == 0:
                next_ranges.append((a, b))
                continue
            next_ranges += [(x, y) for x, y in ((a, start), (end, b)) if y > x]
        ranges = next_ranges
    return ranges


def choose_end_card(
    preferred: SourceScene | None,
    segments: list[Segment],
    scenes: list[SourceScene],
    excluded: list[tuple[int, int]],
) -> tuple[SourceScene, int, int, bool]:
    """Closing frames for the CTA card that avoid every cut off-strategy span."""
    candidates: list[SourceScene] = []
    for scene in [preferred, *(s.scene for s in reversed(segments)), *reversed(scenes)]:
        if scene is not None and scene not in candidates:
            candidates.append(scene)
    for scene in candidates:
        usable = [
            r for r in _clean_ranges(scene, excluded) if r[1] - r[0] >= MIN_END_CARD_MS
        ]
        if usable:
            start, end = usable[-1]
            return scene, max(start, end - END_CARD_MS), end, scene is not candidates[0]
    scene = candidates[0]
    return (
        scene,
        max(scene.source_start_ms, scene.source_end_ms - END_CARD_MS),
        scene.source_end_ms,
        False,
    )


def extend_to_minimum(
    segments: list[Segment],
    *,
    required_ms: int,
    max_ms: int | None,
    end_card_ms: int,
    excluded: list[tuple[int, int]],
    card: tuple[str, int, int],
    log: RuleLog,
) -> None:
    """Lengthen kept segments inside their own scene (never into cut spans)."""
    deficit = required_ms - total_ms(segments, end_card_ms)
    if max_ms:
        deficit = min(deficit, max_ms - total_ms(segments, end_card_ms))
    if deficit <= 0:
        return
    gained = 0
    for seg in segments:
        if deficit <= 0:
            break
        limit = seg.scene.source_end_ms
        blockers = [s for s, _ in excluded if s >= seg.end]
        blockers += [
            other.start
            for other in segments
            if other is not seg
            and other.scene.scene_id == seg.scene.scene_id
            and other.start >= seg.end
        ]
        if card[0] == seg.scene.scene_id and card[1] >= seg.end:
            blockers.append(card[1])
        limit = min([limit, *blockers])
        grow = max(0, min(deficit, limit - seg.end))
        if grow:
            seg.end += grow
            deficit -= grow
            gained += grow
    if gained:
        log.notes.append(
            f"Extended kept scenes by {gained} ms so the edit fits the localized "
            "voiceover."
        )
    if deficit > 0:
        message = (
            f"The edit is {deficit} ms shorter than the localized voiceover needs."
        )
        log.warnings = [
            w for w in log.warnings if not w.endswith("localized voiceover needs.")
        ]
        log.warnings.append(message)


def enforce_caption_timing(segments: list[Segment], log: RuleLog) -> None:
    """Shorten, move or drop captions until each is >= 1.2 s and <= 17 chars/s."""
    for index, seg in enumerate(segments):
        caption = seg.caption
        if caption is None or caption_fits(caption, seg.duration):
            continue
        before = (
            f"{len(caption)} chars in {seg.duration} ms "
            f"({caption_cps(caption, seg.duration)} chars/s)"
        )
        if seg.duration >= MIN_CAPTION_MS:
            short = shorten_caption(caption, max_caption_chars(seg.duration))
            if short:
                seg.caption = short
                log.notes.append(
                    f"Shortened caption {quote(caption, 40)} on {seg.scene.scene_id} "
                    f"to {quote(short, 40)} ({before} was over the reading limit)."
                )
                continue
        seg.caption = None
        for offset in (1, -1, 2, -2):
            j = index + offset
            if 0 <= j < len(segments) and segments[j].caption is None:
                target = segments[j]
                if caption_fits(caption, target.duration):
                    target.caption = caption
                    log.notes.append(
                        f"Moved caption {quote(caption, 40)} from "
                        f"{seg.scene.scene_id} ({before}) to the longer "
                        f"{target.scene.scene_id} ({target.duration} ms)."
                    )
                    break
        else:
            log.notes.append(
                f"Dropped caption {quote(caption, 40)} on {seg.scene.scene_id}: "
                f"{before} breaks the reading limits and no longer scene was free."
            )


def _items_during(
    on_screen: list[dict[str, Any]], seg: Segment
) -> list[dict[str, Any]]:
    return [
        item
        for item in on_screen
        if _overlap(seg.start, seg.end, item["start_ms"], item["end_ms"]) > 0
    ]


def fallback_caption(
    candidates: list[str], duration_ms: int, used: set[str]
) -> str | None:
    fitting = [c for c in candidates if caption_fits(c, duration_ms)]
    for caption in [*(c for c in fitting if c not in used), *fitting]:
        return caption
    for caption in candidates:
        short = shorten_caption(caption, max_caption_chars(duration_ms))
        if short and caption_fits(short, duration_ms):
            return short
    return None


def drop_uncoverable_short_segments(
    segments: list[Segment],
    cover: list[Conflict],
    *,
    min_output_ms: int,
    end_card_ms: int,
    log: RuleLog,
) -> list[Segment]:
    """A scene too short to carry a caption cannot hide off-strategy text: drop it."""
    kept = list(segments)
    for seg in list(segments):
        if seg.duration >= MIN_CAPTION_MS or len(kept) <= 1:
            continue
        hits = [c for c in cover if _overlap(seg.start, seg.end, c.start_ms, c.end_ms)]
        if not hits:
            continue
        if total_ms(kept, end_card_ms) - seg.duration < min_output_ms:
            continue
        kept.remove(seg)
        log.notes.append(
            f"Dropped {seg.scene.scene_id} ({seg.start}-{seg.end} ms, {seg.duration} ms): "
            f"too short for a readable caption covering {quote(hits[0].text, 40)} "
            f"({hits[0].reason})."
        )
    return kept


def place_captions(
    segments: list[Segment],
    *,
    zone: NormalizedBox,
    on_screen: list[dict[str, Any]],
    cover: list[Conflict],
    source_text_needs_cover: bool,
    fallback_captions: list[str],
    log: RuleLog,
) -> None:
    """Give each caption a box over its scene's burned-in source text."""
    cover_ids = {c.evidence_id for c in cover}
    used: set[str] = {s.caption for s in segments if s.caption}
    for index, seg in enumerate(segments):
        during = [i for i in _items_during(on_screen, seg) if i.get("box")]
        required = [i for i in during if i["evidence_id"] in cover_ids]
        desired = during if source_text_needs_cover else required
        if required and seg.caption is None:
            caption = fallback_caption(fallback_captions, seg.duration, used)
            if caption:
                seg.caption = caption
                used.add(caption)
                log.notes.append(
                    f"Added caption {quote(caption, 40)} on {seg.scene.scene_id} to "
                    f"cover off-strategy on-screen {quote(required[0]['text'], 40)}."
                )
        if seg.caption is None:
            for item in desired:
                log.leak(
                    item,
                    index,
                    "no_caption_on_scene",
                    item["evidence_id"] in cover_ids,
                )
            continue
        chosen: list[dict[str, Any]] = []
        box: NormalizedBox | None = None
        attempts = (
            [desired, required] + [[i] for i in required] + [[i] for i in desired]
        )
        for group in attempts:
            if not group:
                continue
            box, _ = cover_box(zone, [i["box"] for i in group])
            if box is not None:
                chosen = group
                break
        if box is None:
            box = default_caption_box(zone)
            if any(boxes_intersect(i["box"], box) for i in during):
                top = top_caption_box(zone)
                if not any(boxes_intersect(i["box"], top) for i in during):
                    box = top
        covered_ids = {i["evidence_id"] for i in chosen}
        box, blocked = clear_box(
            box,
            keep=[i["box"] for i in chosen],
            avoid=[i for i in during if i["evidence_id"] not in covered_ids],
        )
        for item in blocked:
            log.leak(
                item,
                index,
                "caption_overlaps_uncovered_text",
                item["evidence_id"] in cover_ids,
            )
        seg.box = box
        seg.covers = [i["evidence_id"] for i in chosen]
        blocked_ids = {i["evidence_id"] for i in blocked}
        for item in desired:
            if item["evidence_id"] in seg.covers or item["evidence_id"] in blocked_ids:
                continue
            _, reason = cover_box(zone, [item["box"]])
            log.leak(
                item,
                index,
                reason or "second_text_region",
                item["evidence_id"] in cover_ids,
            )


def final_caption_check(
    segments: list[Segment], log: RuleLog, on_screen: list[dict[str, Any]]
) -> None:
    by_id = {item["evidence_id"]: item for item in on_screen}
    for index, seg in enumerate(segments):
        if seg.caption and not caption_fits(seg.caption, seg.duration):
            log.notes.append(
                f"Dropped caption {quote(seg.caption, 40)} on {seg.scene.scene_id}: "
                "it still breaks the reading limits."
            )
            for evidence_id in seg.covers:
                if evidence_id in by_id:
                    log.leak(by_id[evidence_id], index, "no_caption_on_scene", False)
            seg.caption, seg.box, seg.covers = None, None, []


def required_output_ms(
    *, voiceover_ms: int | None, placement_min_ms: int | None, source_ms: int
) -> int:
    """Shortest acceptable edit: >= 8 s, the verified minimum, and long enough that
    the estimated voiceover fills at most VOICEOVER_FILL of it (estimate headroom)."""
    floor = max(MIN_OUTPUT_MS, placement_min_ms or 0)
    if voiceover_ms:
        floor = max(floor, math.ceil(voiceover_ms / VOICEOVER_FILL))
    return min(floor, source_ms)
