"""Minimal-change localization rules for N14 (audio) and N15 (on-screen text).

Product decision (2026-12-13): the localized video must differ as little as
possible from the original. Only country-specific elements change:

* On-screen text: an N03 OCR item is replaced in place (``TextReplacement``)
  only when it carries the message in the source language, or is a price /
  currency, URL, phone number, legal/age notice or CTA. Logos, brand names,
  artist names and displayed lyrics are kept. Text that contradicts the
  approved strategy is no longer cut; it is kept and flagged for the human
  reviewer (N25).
* Audio: music / singing is never touched. A localized voiceover is produced
  only when the source has direct-address speech in another language that
  carries the offer; otherwise the source audio is kept everywhere.
* Footage: every source frame is kept, in order, at its original length.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from app.infrastructure.workflows.campaign_generation.artifacts import (
    NormalizedBox,
    TextReplacement,
)
from app.infrastructure.workflows.campaign_generation.creative.edit_rules import (
    END_CARD_MS,
    StrategyTextRules,
    detect_strategy_conflicts,
    end_card_box,
)
from app.infrastructure.workflows.campaign_generation.creative.edl import (
    CAPTION_FONT,
    END_CARD_FONT_PX,
)
from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    CONSERVATIVE_SAFE_ZONE,
    SourceMedia,
    SourceText,
)
from app.infrastructure.workflows.campaign_generation.creative.llm import (
    TextLocalizationResponse,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_video_edit import (
    PlannedScene,
    SourceScene,
    TextOverlay,
    VideoEditPlan,
)

SpeechKind = Literal["singing", "dialogue", "direct_address"]
ReplacementReason = Literal[
    "source_language_message", "price_currency", "url", "phone", "legal", "cta"
]

# Expand each OCR box by this much on every side so the cover hides glyph edges.
BOX_MARGIN = 0.01
MAX_REPLACEMENTS_PER_SCENE = 20

_MUSIC_NOTE = re.compile(
    r"\b(vocals?|sing\w*|song|lyrics?|rap\w*|music video|concert|performance|"
    r"chorus|verse|karaoke)\b",
    re.IGNORECASE,
)
_CURRENCY = r"(€|eur|euro|euros|lei|ron|\$|usd|£|gbp|лв|лева|bgn|chf|pln|zł|kč|huf)"
_PRICE = re.compile(
    rf"(\d[\d.,]*\s?{_CURRENCY}\b|[€$£]\s?\d|\b{_CURRENCY}\s?\d)", re.IGNORECASE
)
# Bare domains need a >= 3-char label and a TLD that is not a common word, so
# "do.it" / "go.at" never count; www./http(s):// URLs always do.
_URL = re.compile(
    r"(https?://\S+|www\.\S+|\b[\w-]{3,}\.(com|ro|bg|de|eu|net|org|io|app|shop|"
    r"co\.uk|uk|ch|fr|pl|hu|cz)\b)",
    re.IGNORECASE,
)
# A phone number starts with +, 00 or 0 (national trunk prefix); dates such as
# 12.07.2026 or 10-14.07.2026 are excluded explicitly.
_PHONE = re.compile(r"(?<![\w.+])(?:\+|00|0)\d[\d\s()./-]{6,}\d(?!\d)")
_DATE = re.compile(r"\b\d{1,2}(?:\s?[-–]\s?\d{1,2})?[./-]\d{1,2}[./-]\d{2,4}\b")
# Legal/age notices and CTAs: English plus the target markets (ro, bg, de). The
# model's change/keep choice covers the rest; these are only the floor.
_LEGAL = re.compile(
    r"(\b1[2468]\+|\b21\+|terms|conditions|t&c|disclaimer|age restrict\w*|"
    r"drink responsibly|gambl\w* responsibly|©|termeni|condiții|"
    r"consum\w* responsabil|условия|отговорно|AGB|Teilnahmebedingungen|"
    r"verantwortungs\w*)",
    re.IGNORECASE,
)
_CTA = re.compile(
    r"\b(get your|get tickets?|buy|book now|order|grab|shop now|sign up|register|"
    r"subscribe|download|tickets? (on sale|now|available)|link in bio|swipe up|"
    r"tap (the )?link|click|cumpără|ia-ți|rezervă|comandă|купи|вземи|поръчай|"
    r"резервирай|kauf\w*|jetzt (buchen|sichern|bestellen)|hol dir)\b",
    re.IGNORECASE,
)
_OFFER_SPEECH = re.compile(
    rf"({_PRICE.pattern}|{_URL.pattern}|\b(tickets?|buy|book|order|discount|promo|"
    r"code|link in bio|sign up|register|subscribe|download|shop)\b)",
    re.IGNORECASE,
)


def _base(language: str | None) -> str:
    return (language or "").lower().replace("_", "-").split("-")[0]


# ------------------------------------------------------------------ audio (N14)
@dataclass(frozen=True)
class AudioPlan:
    voiceover_required: bool
    reason: str
    speech: list[dict[str, Any]] = field(default_factory=list)
    review_flag: bool = False

    @property
    def singing_present(self) -> bool:
        return any(item["kind"] == "singing" for item in self.speech)

    def report(self) -> dict[str, Any]:
        counts: dict[str, int] = {}
        for item in self.speech:
            counts[item["kind"]] = counts.get(item["kind"], 0) + 1
        return {
            "voiceover_required": self.voiceover_required,
            "reason": self.reason,
            "speech_kinds": counts,
            "singing_present": self.singing_present,
            "review_flag": self.review_flag,
            "speech": self.speech[:60],
        }


def _infer_kind(text: str) -> tuple[SpeechKind, str]:
    if _OFFER_SPEECH.search(text) or _CTA.search(text):
        return "direct_address", "inferred: speech carries offer/CTA terms"
    return "dialogue", "inferred: speech without offer terms"


def classify_audio(text: SourceText, target_language: str) -> AudioPlan:
    """Per-segment speech kind (N03 v1.1 ``speech_kind``); voiceover only when
    needed and never when any segment is singing.

    Missing/unknown kind: singing when N03 reports music, else inferred from the
    text (offer/CTA terms -> direct address)."""
    source = _base(text.detected_language)
    target = _base(target_language)
    speech: list[dict[str, Any]] = []
    for item in text.speech:
        kind: SpeechKind
        reported = item.get("speech_kind")
        if reported in ("singing", "dialogue", "direct_address"):
            kind, why = reported, "N03 speech_kind"
        elif text.music_present:
            kind, why = "singing", "N03 kind unknown and music present"
        else:
            kind, why = _infer_kind(item["text"])
        speech.append(
            {
                "evidence_id": item["evidence_id"],
                "text": item["text"][:120],
                "start_ms": item["start_ms"],
                "end_ms": item["end_ms"],
                "language": _base(item.get("language")) or source,
                "kind": kind,
                "reason": why,
            }
        )
    singing = [s for s in speech if s["kind"] == "singing"]
    offer_speech = [
        s for s in speech if s["kind"] == "direct_address" and s["language"] != target
    ]
    if offer_speech and singing:
        # Full-length mix_approved would put TTS over the performance.
        return AudioPlan(
            False,
            f"{len(offer_speech)} direct-address segment(s) carry the offer, but "
            f"{len(singing)} segment(s) are singing: no voiceover over the "
            "performance - flagged for human review.",
            speech,
            review_flag=True,
        )
    if offer_speech:
        return AudioPlan(
            True,
            f"{len(offer_speech)} direct-address source-language segment(s) carry "
            "the offer; a localized voiceover replaces them.",
            speech,
        )
    if not speech:
        reason = "No source speech; the original audio is kept."
    elif singing:
        reason = "Source audio is music/singing; it is never replaced."
    else:
        reason = (
            "Source speech carries no offer in another language; the original "
            "audio is kept (subtitles are the least invasive option)."
        )
    return AudioPlan(False, reason, speech)


# ----------------------------------------------------------- on-screen text (N15)
def rule_reason(text: str) -> ReplacementReason | None:
    """Deterministic CHANGE categories that never depend on the model."""
    if _PRICE.search(text):
        return "price_currency"
    if _CTA.search(text):
        return "cta"
    if _URL.search(text):
        return "url"
    if any(not _DATE.fullmatch(m.group(0).strip()) for m in _PHONE.finditer(text)):
        return "phone"
    if _LEGAL.search(text):
        return "legal"
    return None


def max_characters(source_text: str) -> int:
    """Room for the localized text in the original box (target languages run
    ~20% longer; the renderer fits the text to the box)."""
    return max(6, math.ceil(len(source_text.strip()) * 1.2) + 2)


def expand_box(box: dict[str, float]) -> NormalizedBox:
    x0 = max(0.0, box["x"] - BOX_MARGIN)
    y0 = max(0.0, box["y"] - BOX_MARGIN)
    x1 = min(1.0, box["x"] + box["width"] + BOX_MARGIN)
    y1 = min(1.0, box["y"] + box["height"] + BOX_MARGIN)
    return NormalizedBox(x=x0, y=y0, width=x1 - x0, height=y1 - y0)


@dataclass(frozen=True)
class TextDecision:
    evidence_id: str
    source_text: str
    start_ms: int
    end_ms: int
    box: dict[str, float] | None
    action: Literal["change", "keep"]
    reason: str
    rule_reason: ReplacementReason | None = None
    text: str | None = None

    def report(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "source_text": self.source_text[:200],
            "action": self.action,
            "reason": self.reason,
            "localized_text": self.text,
            "start_ms": self.start_ms,
            "end_ms": self.end_ms,
            "box": self.box,
        }


def localization_items(
    on_screen: list[dict[str, Any]], *, source_language: str | None, target: str
) -> list[dict[str, Any]]:
    """Every OCR item with the code's hint, sent to the model (plan_video_edit v1.2)."""
    same_language = _base(source_language) == _base(target)
    return [
        {
            "evidence_id": item["evidence_id"],
            "source_text": item["text"][:300],
            "on_screen_ms": [item["start_ms"], item["end_ms"]],
            "must_change_reason": rule_reason(item["text"]),
            "source_language_is_target": same_language,
            "max_characters": max_characters(item["text"]),
        }
        for item in on_screen
    ]


def _same_text(a: str, b: str) -> bool:
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


def decide_text(
    on_screen: list[dict[str, Any]],
    response: TextLocalizationResponse | None,
    *,
    source_language: str | None,
    target: str,
) -> list[TextDecision]:
    """Combine code rules (forced CHANGE) with the model's keep/change choice."""
    by_id = {item.evidence_id: item for item in (response.items if response else [])}
    same_language = _base(source_language) == _base(target)
    decisions: list[TextDecision] = []
    for item in on_screen:
        forced = rule_reason(item["text"])
        model = by_id.get(item["evidence_id"])
        localized = (model.text or "").strip() if model and model.text else None
        base = {
            "evidence_id": item["evidence_id"],
            "source_text": item["text"],
            "start_ms": item["start_ms"],
            "end_ms": item["end_ms"],
            "box": item.get("box"),
        }
        if (forced or (model and model.action == "change")) and (
            localized is not None and _same_text(localized, item["text"])
        ):
            # A cover + retyped identical text is a visible change for nothing.
            decisions.append(
                TextDecision(
                    **base, action="keep", reason="identical_after_localization"
                )
            )
        elif forced:
            if same_language and not localized:
                decisions.append(
                    TextDecision(
                        **base, action="keep", reason="already_target_language"
                    )
                )
            else:
                decisions.append(
                    TextDecision(
                        **base,
                        action="change",
                        reason=forced,
                        rule_reason=forced,
                        text=localized,
                    )
                )
        elif same_language:
            decisions.append(
                TextDecision(**base, action="keep", reason="already_target_language")
            )
        elif model and model.action == "change":
            decisions.append(
                TextDecision(
                    **base,
                    action="change",
                    reason="source_language_message",
                    text=localized,
                )
            )
        else:
            kind = (model.kind if model else None) or "unclassified"
            decisions.append(TextDecision(**base, action="keep", reason=kind))
    return decisions


def strategy_flags(
    on_screen: list[dict[str, Any]], rules: StrategyTextRules
) -> list[dict[str, Any]]:
    """Strategy conflicts are kept on screen and flagged for N25 (never cut)."""
    return [
        {**c.report(), "action": "kept_flagged_for_review"}
        for c in detect_strategy_conflicts(on_screen, rules)
    ]


# ------------------------------------------------------------------ end card
_DISCLAIMER_RULE = re.compile(
    r"(disclaimer|legal notice|mandatory|must (appear|be shown|show|display)|"
    r"obligatori\w*|задължител\w*|pflicht\w*)",
    re.IGNORECASE,
)
_QUOTED = re.compile(r"[\"“„«]([^\"”“«»]{2,200})[\"”»]")


@dataclass(frozen=True)
class EndCardDecision:
    """C5: an end card only when it brings a benefit (mandatory legal notice)."""

    decision: Literal["none", "add"]
    reason: str
    benefit: Literal["mandatory_legal_notice"] | None = None
    text: str | None = None
    duration_ms: int | None = None
    evidence_ids: list[str] = field(default_factory=list)

    def report(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "benefit": self.benefit,
            "reason": self.reason,
            "text": self.text,
            "duration_ms": self.duration_ms,
            "evidence_ids": self.evidence_ids,
        }


def mandatory_disclaimers(rules: StrategyTextRules) -> list[str]:
    """Quoted disclaimer texts the approved strategy requires in the video."""
    found: list[str] = []
    for line in [*rules.brand_constraints, *rules.scene_instructions]:
        if _DISCLAIMER_RULE.search(line):
            found += [m.group(1).strip() for m in _QUOTED.finditer(line)]
    return list(dict.fromkeys(t for t in found if t))


def decide_end_card(
    *,
    disclaimers: list[str],
    on_screen: list[dict[str, Any]],
    audio: AudioPlan,
    lyrics_present: bool,
    source_duration_ms: int,
    max_duration_ms: int | None,
) -> EndCardDecision:
    if not disclaimers:
        return EndCardDecision(
            "none", "The approved strategy requires no target-market disclaimer."
        )
    shown = " ".join(item["text"] for item in on_screen).casefold()
    missing = [d for d in disclaimers if d.casefold() not in shown]
    if not missing:
        return EndCardDecision(
            "none", "Every mandatory disclaimer is already on screen in the source."
        )
    if audio.singing_present or lyrics_present:
        return EndCardDecision(
            "none",
            "A mandatory disclaimer is missing, but the source is a sung "
            "performance: no end card (flagged for human review).",
        )
    if max_duration_ms and source_duration_ms + END_CARD_MS > max_duration_ms:
        return EndCardDecision(
            "none",
            "A mandatory disclaimer is missing, but an end card would exceed the "
            "verified maximum duration (flagged for human review).",
        )
    return EndCardDecision(
        "add",
        "The approved strategy requires a disclaimer the source never shows.",
        benefit="mandatory_legal_notice",
        text="\n".join(missing[:3])[:500],
        duration_ms=END_CARD_MS,
    )


# ------------------------------------------------------------------ edit plan
@dataclass
class MinimalEdit:
    plan: VideoEditPlan
    replacements: list[list[TextReplacement]]
    decisions: list[TextDecision]
    flags: list[dict[str, Any]]
    warnings: list[str]
    no_change: bool
    context_scenes: list[SourceScene]
    end_card: EndCardDecision
    end_card_index: int | None = None
    dropped_replacements: list[str] = field(default_factory=list)


def build_minimal_edit(
    *,
    media: SourceMedia,
    decisions: list[TextDecision],
    flags: list[dict[str, Any]],
    audio: AudioPlan,
    end_card: EndCardDecision | None = None,
    zone: NormalizedBox | None = None,
    language_code: str = "",
    strategy_id: Any,
    copy_artifact_id: Any,
) -> MinimalEdit:
    """Keep the full source in order; attach in-place text replacements."""
    warnings: list[str] = []
    changes = [d for d in decisions if d.action == "change"]
    for d in changes:
        if not d.text:
            warnings.append(
                f"No localized text for on-screen {d.source_text[:60]!r} "
                f"({d.evidence_id}); it stays in the source language."
            )
        elif d.box is None:
            warnings.append(
                f"On-screen {d.source_text[:60]!r} ({d.evidence_id}) has no box; "
                "it cannot be replaced in place."
            )
        elif len(d.text) > max_characters(d.source_text):
            warnings.append(
                f"Localized {d.text[:60]!r} is longer than its box allows "
                f"({len(d.text)} > {max_characters(d.source_text)} chars); the "
                "renderer must shrink it."
            )
    usable = [d for d in changes if d.text and d.box is not None]
    replaced_ids = {d.evidence_id for d in usable}
    for flag in flags:
        handling = (
            "localized in place with the content kept"
            if flag["evidence_id"] in replaced_ids
            else "kept unchanged"
        )
        warnings.append(
            f"Source on-screen {flag['text'][:60]!r} contradicts the approved "
            f"strategy ({flag['reason']}); {handling} - flagged for human review "
            "(N25), never cut automatically."
        )

    full = SourceScene(
        scene_id="source-full",
        source_asset_id=media.source_asset_id,
        source_start_ms=0,
        source_end_ms=media.duration_ms,
        representative_frame_ms=media.duration_ms // 2,
    )
    scenes = [full]

    def windows(scene: SourceScene) -> list[TextReplacement]:
        result: list[TextReplacement] = []
        for d in usable:
            start = max(d.start_ms, scene.source_start_ms)
            end = min(d.end_ms, scene.source_end_ms)
            if end - start <= 0 or d.box is None or d.text is None:
                continue
            reason: ReplacementReason = d.rule_reason or "source_language_message"
            result.append(
                TextReplacement(
                    text=d.text[:500],
                    source_text=d.source_text[:500],
                    box=expand_box(d.box),
                    start_ms=start - scene.source_start_ms,
                    end_ms=end - scene.source_start_ms,
                    reason=reason,
                    evidence_ids=[d.evidence_id],
                )
            )
        return result

    dropped: list[str] = []
    per_scene = [windows(full)]
    if len(per_scene[0]) > MAX_REPLACEMENTS_PER_SCENE:
        # Split only where needed: fall back to the inspected N02 scenes.
        scenes = list(media.scenes)
        per_scene = [windows(scene) for scene in scenes]
        for scene, items in zip(scenes, per_scene, strict=True):
            if len(items) > MAX_REPLACEMENTS_PER_SCENE:
                extra = items[MAX_REPLACEMENTS_PER_SCENE:]
                dropped += [i for r in extra for i in r.evidence_ids]
                warnings.append(
                    f"{scene.scene_id}: {len(items)} replacements, only the first "
                    f"{MAX_REPLACEMENTS_PER_SCENE} are kept; not localized: "
                    + ", ".join(i for r in extra for i in r.evidence_ids)[:200]
                )
        per_scene = [items[:MAX_REPLACEMENTS_PER_SCENE] for items in per_scene]

    audio_action: Literal["keep", "mix_approved"] = (
        "mix_approved" if audio.voiceover_required else "keep"
    )
    planned: list[PlannedScene] = []
    cursor = 0
    for scene, items in zip(scenes, per_scene, strict=True):
        planned.append(
            PlannedScene(
                source_scene_id=scene.scene_id,
                source_asset_id=media.source_asset_id,
                source_in_ms=scene.source_start_ms,
                source_out_ms=scene.source_end_ms,
                output_start_ms=cursor,
                operation="keep",
                audio_action=audio_action,
                evidence_ids=[i for r in items for i in r.evidence_ids][:30],
                rationale=(
                    f"Original footage kept; {len(items)} on-screen text item(s) "
                    "localized in place."
                    if items
                    else "Original footage kept unchanged."
                ),
            )
        )
        cursor += scene.source_end_ms - scene.source_start_ms
    card = end_card or EndCardDecision("none", "End card not evaluated.")
    card_index: int | None = None
    if card.decision == "add" and card.text:
        last = scenes[-1]
        box = end_card_box(zone or CONSERVATIVE_SAFE_ZONE)
        planned.append(
            PlannedScene(
                source_scene_id=last.scene_id,
                source_asset_id=media.source_asset_id,
                source_in_ms=max(
                    last.source_start_ms,
                    last.source_end_ms - (card.duration_ms or END_CARD_MS),
                ),
                source_out_ms=last.source_end_ms,
                output_start_ms=cursor,
                operation="overlay",
                audio_action="keep",
                overlay=TextOverlay(
                    text=card.text,
                    language_code=language_code or "und",
                    x=box.x,
                    y=box.y,
                    width=box.width,
                    height=box.height,
                    font_family=CAPTION_FONT,
                    font_size_px=END_CARD_FONT_PX,
                ),
                rationale=f"End card: {card.benefit} - {card.reason}"[:2000],
            )
        )
        cursor += planned[-1].duration_ms
        card_index = len(planned) - 1
        per_scene.append([])
    no_change = not usable and not audio.voiceover_required and card_index is None
    plan = VideoEditPlan(
        strategy_artifact_id=strategy_id,
        copy_artifact_id=copy_artifact_id,
        scenes=planned,
        output_duration_ms=cursor,
        end_card_cta=card.text if card_index is not None else None,
        non_translation_change=None,
        warnings=warnings[:100],
    )
    return MinimalEdit(
        plan=plan,
        replacements=per_scene,
        decisions=decisions,
        flags=flags,
        warnings=warnings,
        no_change=no_change,
        context_scenes=scenes,
        end_card=card,
        end_card_index=card_index,
        dropped_replacements=dropped,
    )
