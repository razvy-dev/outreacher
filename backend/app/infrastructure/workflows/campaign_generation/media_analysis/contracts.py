"""Wire (provider) and persisted payload contracts for N02/N03/N23.

Wire models are deliberately loose (plain types, no numeric bounds) so the
provider JSON schema is accepted; ``normalize_*`` functions then clamp/drop
invalid items into the strict persisted models (Alex's N03 ``SpeechSpan`` /
``TextBox`` / ``TranscriptOcrResult`` are reused as the core of N03).
"""

from __future__ import annotations

import re
from typing import Any, Literal, cast, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.infrastructure.workflows.campaign_generation.nodes.transcribe_and_ocr import (
    SpeechSpan,
    TextBox,
    TranscriptOcrResult,
)

LOW_CONFIDENCE_THRESHOLD = 0.65
_LANG_RE = re.compile(r"^[a-z]{2,3}(?:-[A-Za-z]{2,4})?$")
_MAX_SPEECH = 2000
_MAX_TEXT = 2000
_MAX_ISSUES = 200
OCR_BOX_FORMAT = "box_2d_1000"
LYRICS_WARNING = (
    "Source vocals are sung; lyrics are kept in the original and never translated."
)

SpeechKind = Literal["direct_address", "dialogue", "singing", "unknown"]
_SPEECH_KINDS: frozenset[str] = frozenset(get_args(SpeechKind))


def normalize_speech_kind(value: Any) -> SpeechKind:
    """Strip + lower-case; anything missing or unrecognized becomes ``unknown``."""
    if isinstance(value, str):
        kind = value.strip().lower()
        if kind in _SPEECH_KINDS:
            return cast(SpeechKind, kind)
    return "unknown"


# --------------------------------------------------------------------------- N03
class WireSpeechSegment(BaseModel):
    start_ms: int
    end_ms: int
    text: str
    language: str | None = None
    confidence: float
    unintelligible: bool = False
    # Loose on the wire (v1.1); normalized to ``SpeechKind`` in normalize_*.
    speech_kind: str = "unknown"


class WireOnScreenText(BaseModel):
    """v1.1 sends ``box_2d``; v1.0 objects with ``x, y, width, height`` stay valid."""

    text: str
    start_ms: int
    end_ms: int
    # [ymin, xmin, ymax, xmax], 0-1000, origin top-left (prompt v1.1). Floats
    # are accepted so one fractional coordinate cannot reject the whole reply.
    box_2d: list[float] | None = None
    x: float | None = None
    y: float | None = None
    width: float | None = None
    height: float | None = None
    confidence: float


class WireVisibleProduct(BaseModel):
    """Observable product/brand presence; never an inferred audience attribute."""

    description: str
    brand_or_label: str | None = None
    demonstration: str | None = None
    confidence: float = 0.5


class WireVisualSceneObservation(BaseModel):
    """Observable visual content for one source scene.

    This wire contract deliberately excludes emotional/persuasive meaning and
    demographic or sensitive-attribute guesses. Those interpretations, when
    evidence-backed, belong to N04 as separate inferred observations.
    """

    scene_id: str | None = None
    start_ms: int
    end_ms: int
    observable_actions: list[str] = Field(default_factory=list)
    visible_products: list[WireVisibleProduct] = Field(default_factory=list)
    demonstrations: list[str] = Field(default_factory=list)
    salient_visual_context: list[str] = Field(default_factory=list)
    confidence: float = 0.5
    missing_reason: str | None = None


class WireTranscriptOcr(BaseModel):
    detected_language: str | None = None
    speech_present: bool
    music_present: bool
    speech_segments: list[WireSpeechSegment]
    on_screen_text: list[WireOnScreenText]
    visual_scene_observations: list[WireVisualSceneObservation] = Field(
        default_factory=list
    )
    notes: list[str] = Field(default_factory=list)


class SpeechSegment(BaseModel):
    """Richer per-segment view (adds language/unintelligible to ``SpeechSpan``)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=5000)
    language: str | None = Field(default=None, max_length=8)
    confidence: float = Field(ge=0.0, le=1.0)
    unintelligible: bool = False
    needs_review: bool = False
    # Absent on payloads persisted before prompt v1.1 -> ``unknown``.
    speech_kind: SpeechKind = "unknown"

    @field_validator("speech_kind", mode="before")
    @classmethod
    def _coerce_speech_kind(cls, value: Any) -> SpeechKind:
        return normalize_speech_kind(value)


class NormalizedTranscriptOcr(BaseModel):
    core: TranscriptOcrResult
    # Every segment (singing included), time-ordered; tr-N ids index this list.
    speech_segments: list[SpeechSegment]
    # True only when at least one non-singing segment exists.
    speech_present: bool
    music_present: bool
    # Derived in code: {kind: count} over present kinds; any singing segment.
    speech_kinds: dict[str, int]
    lyrics_present: bool
    dropped_items: int


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _lang(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    return value if _LANG_RE.fullmatch(value) and len(value) <= 8 else None


def _bounds(start_ms: int, end_ms: int, duration_ms: int | None) -> tuple[int, int]:
    start = max(0, int(start_ms))
    end = int(end_ms)
    if duration_ms:
        start = min(start, max(0, duration_ms - 1))
        end = min(end, duration_ms)
    return start, end


def _box_from_wire(item: WireOnScreenText) -> tuple[float, float, float, float] | None:
    """``(x, y, width, height)`` in 0-1 from ``box_2d`` (preferred) or x/y/w/h."""
    box = item.box_2d
    if box is not None and len(box) == 4:
        ymin, xmin, ymax, xmax = (max(0.0, min(1000.0, float(v))) for v in box)
        if ymax > ymin and xmax > xmin:
            return xmin / 1000, ymin / 1000, (xmax - xmin) / 1000, (ymax - ymin) / 1000
    if None in (item.x, item.y, item.width, item.height):
        return None
    return (
        float(cast(float, item.x)),
        float(cast(float, item.y)),
        float(cast(float, item.width)),
        float(cast(float, item.height)),
    )


def normalize_transcript_ocr(
    wire: WireTranscriptOcr, *, duration_ms: int | None
) -> NormalizedTranscriptOcr:
    dropped = 0
    segments: list[SpeechSegment] = []
    for raw in wire.speech_segments[:_MAX_SPEECH]:
        start, end = _bounds(raw.start_ms, raw.end_ms, duration_ms)
        text = raw.text.strip()
        if not text or end <= start:
            dropped += 1
            continue
        confidence = _clamp01(raw.confidence)
        try:
            segments.append(
                SpeechSegment(
                    start_ms=start,
                    end_ms=end,
                    text=text[:5000],
                    language=_lang(raw.language),
                    confidence=confidence,
                    unintelligible=raw.unintelligible,
                    needs_review=raw.unintelligible
                    or confidence < LOW_CONFIDENCE_THRESHOLD,
                    speech_kind=normalize_speech_kind(raw.speech_kind),
                )
            )
        except ValidationError:
            dropped += 1
    segments.sort(key=lambda s: (s.start_ms, s.end_ms))

    boxes: list[TextBox] = []
    for item in wire.on_screen_text[:_MAX_TEXT]:
        start, end = _bounds(item.start_ms, item.end_ms, duration_ms)
        text = item.text.strip()
        raw_box = _box_from_wire(item)
        if raw_box is None:
            dropped += 1
            continue
        x, y = _clamp01(raw_box[0]), _clamp01(raw_box[1])
        width = min(_clamp01(raw_box[2]), 1.0 - x)
        height = min(_clamp01(raw_box[3]), 1.0 - y)
        if not text or end <= start or width <= 0 or height <= 0:
            dropped += 1
            continue
        try:
            boxes.append(
                TextBox(
                    start_ms=start,
                    end_ms=end,
                    text=text[:2000],
                    x=x,
                    y=y,
                    width=width,
                    height=height,
                    confidence=_clamp01(item.confidence),
                )
            )
        except ValidationError:
            dropped += 1
    boxes.sort(key=lambda b: (b.start_ms, b.y, b.x))

    # Sung lyrics never leave N03 as speech: the legacy transcript and
    # low-confidence spans carry non-singing segments only.
    spoken = [s for s in segments if s.speech_kind != "singing"]
    spans = [
        SpeechSpan(
            start_ms=s.start_ms, end_ms=s.end_ms, text=s.text, confidence=s.confidence
        )
        for s in spoken
    ]
    low = [span for span, seg in zip(spans, spoken, strict=True) if seg.needs_review]
    kinds: dict[str, int] = {}
    for s in segments:
        kinds[s.speech_kind] = kinds.get(s.speech_kind, 0) + 1
    lyrics_present = "singing" in kinds
    warnings: list[str] = []
    if dropped:
        warnings.append(f"{dropped} provider item(s) dropped as invalid.")
    if wire.speech_present and not segments:
        warnings.append("Speech reported present but no valid segments returned.")
    if lyrics_present:
        warnings.append(LYRICS_WARNING)
    if not boxes:
        warnings.append("No on-screen text was detected.")
    if low:
        warnings.append(f"{len(low)} speech span(s) need human review.")
    warnings.extend(note.strip()[:300] for note in wire.notes[:5] if note.strip())
    core = TranscriptOcrResult(
        transcript=spans,
        on_screen_text=boxes,
        low_confidence_spans=low,
        detected_language=_lang(wire.detected_language),
        warnings=warnings[:50],
    )
    return NormalizedTranscriptOcr(
        core=core,
        speech_segments=segments,
        speech_present=bool(spoken),
        music_present=wire.music_present,
        speech_kinds=kinds,
        lyrics_present=lyrics_present,
        dropped_items=dropped,
    )


# ------------------------------------------------------------- visual evidence
class VisibleProductObservation(BaseModel):
    """Observable product/brand presence inside one scene."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    description: str = Field(min_length=1, max_length=500)
    brand_or_label: str | None = Field(default=None, max_length=255)
    demonstration: str | None = Field(default=None, max_length=500)
    confidence: float = Field(ge=0.0, le=1.0)


class VisualSceneObservation(BaseModel):
    """Persisted observable visual evidence for one source-scene time range.

    ``content_kind`` is deliberately fixed to observable content. Emotional or
    persuasive interpretation is not part of this artifact; N04 may infer that
    meaning separately and cite this evidence by id/time range.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str = Field(min_length=1, max_length=128)
    scene_id: str = Field(min_length=1, max_length=128)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    content_kind: Literal["observable"] = "observable"
    observable_actions: list[str] = Field(default_factory=list, max_length=20)
    visible_products: list[VisibleProductObservation] = Field(
        default_factory=list, max_length=20
    )
    demonstrations: list[str] = Field(default_factory=list, max_length=20)
    salient_visual_context: list[str] = Field(default_factory=list, max_length=20)
    confidence: float = Field(ge=0.0, le=1.0)
    missing_reason: str | None = Field(default=None, max_length=500)


class VisualSceneCoverage(BaseModel):
    """Per-scene coverage record making missing/low-quality evidence explicit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scene_id: str = Field(min_length=1, max_length=128)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    status: Literal["observed", "low_confidence", "missing"]
    evidence_id: str | None = Field(default=None, max_length=128)
    reason: str | None = Field(default=None, max_length=500)


class NormalizedVisualScenes(BaseModel):
    observations: list[VisualSceneObservation]
    coverage: list[VisualSceneCoverage]
    dropped_items: int


def _clean_strings(values: list[str], *, max_items: int, max_length: int) -> list[str]:
    cleaned: list[str] = []
    for value in values[:max_items]:
        text = " ".join(str(value).split())[:max_length].strip()
        if text and text not in cleaned:
            cleaned.append(text)
    return cleaned


def indexed_scene_candidates(
    raw_candidates: object, *, duration_ms: int | None
) -> list[dict[str, Any]]:
    """Clamp N02 scene ranges and assign the same fallback ids downstream uses."""

    if not isinstance(raw_candidates, list) or not duration_ms or duration_ms <= 0:
        return []
    spans: list[tuple[str | None, int, int, dict[str, Any]]] = []
    for item in raw_candidates:
        if not isinstance(item, dict):
            continue
        try:
            start = max(0, int(item.get("start_ms")))
            end = min(duration_ms, int(item.get("end_ms")))
        except TypeError, ValueError:
            continue
        if end - start < 200:
            continue
        raw_id = item.get("scene_id")
        spans.append((str(raw_id)[:120] if raw_id else None, start, end, dict(item)))
    spans.sort(key=lambda span: span[1])
    if not spans:
        spans = [(None, 0, duration_ms, {})]
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, (raw_id, start, end, item) in enumerate(spans, start=1):
        scene_id = raw_id if raw_id and raw_id not in seen else None
        if scene_id is None:
            scene_id = f"scene-{index}"
            suffix = 2
            while scene_id in seen:
                scene_id = f"scene-{index}-{suffix}"
                suffix += 1
        seen.add(scene_id)
        normalized = dict(item)
        normalized.update({"scene_id": scene_id, "start_ms": start, "end_ms": end})
        result.append(normalized)
    return result[:120]


def normalize_visual_scene_observations(
    wire_observations: list[WireVisualSceneObservation],
    *,
    scene_candidates: list[dict[str, Any]],
    duration_ms: int | None,
) -> NormalizedVisualScenes:
    """Validate visual observations and map them to resolvable scene ids.

    Unmappable, empty or duplicate provider observations are dropped rather than
    replaced with invented descriptions. Every source scene receives a coverage
    row, so missing evidence remains explicit downstream.
    """

    dropped = 0
    candidates = list(scene_candidates)
    by_id = {str(item["scene_id"]): item for item in candidates}
    observations: list[VisualSceneObservation] = []
    used_scenes: set[str] = set()
    for raw in wire_observations[:120]:
        start, end = _bounds(raw.start_ms, raw.end_ms, duration_ms)
        if end <= start:
            dropped += 1
            continue
        candidate = by_id.get(raw.scene_id or "")
        if candidate is None:
            overlapping = [
                item
                for item in candidates
                if min(end, int(item["end_ms"])) - max(start, int(item["start_ms"])) > 0
            ]
            if overlapping:
                candidate = max(
                    overlapping,
                    key=lambda item: (
                        min(end, int(item["end_ms"]))
                        - max(start, int(item["start_ms"]))
                    ),
                )
        if candidate is None:
            dropped += 1
            continue
        scene_id = str(candidate["scene_id"])
        if scene_id in used_scenes:
            dropped += 1
            continue
        actions = _clean_strings(raw.observable_actions, max_items=20, max_length=500)
        demonstrations = _clean_strings(
            raw.demonstrations, max_items=20, max_length=500
        )
        context = _clean_strings(
            raw.salient_visual_context, max_items=20, max_length=500
        )
        products: list[VisibleProductObservation] = []
        for product in raw.visible_products[:20]:
            description = " ".join(product.description.split())[:500].strip()
            if not description:
                continue
            products.append(
                VisibleProductObservation(
                    description=description,
                    brand_or_label=(
                        " ".join(product.brand_or_label.split())[:255].strip()
                        if product.brand_or_label
                        else None
                    )
                    or None,
                    demonstration=(
                        " ".join(product.demonstration.split())[:500].strip()
                        if product.demonstration
                        else None
                    )
                    or None,
                    confidence=_clamp01(product.confidence),
                )
            )
        missing_reason = (
            " ".join(raw.missing_reason.split())[:500].strip()
            if raw.missing_reason
            else None
        ) or None
        if not (actions or demonstrations or context or products or missing_reason):
            dropped += 1
            continue
        adjusted_start = max(start, int(candidate["start_ms"]))
        adjusted_end = min(end, int(candidate["end_ms"]))
        if adjusted_end <= adjusted_start:
            dropped += 1
            continue
        used_scenes.add(scene_id)
        observations.append(
            VisualSceneObservation(
                evidence_id=f"vis-{scene_id}"[:128],
                scene_id=scene_id,
                start_ms=adjusted_start,
                end_ms=adjusted_end,
                observable_actions=actions,
                visible_products=products,
                demonstrations=demonstrations,
                salient_visual_context=context,
                confidence=_clamp01(raw.confidence),
                missing_reason=missing_reason,
            )
        )
    observations.sort(key=lambda item: (item.start_ms, item.scene_id))
    by_scene = {item.scene_id: item for item in observations}
    coverage: list[VisualSceneCoverage] = []
    for candidate in candidates:
        scene_id = str(candidate["scene_id"])
        observation = by_scene.get(scene_id)
        if observation is None:
            coverage.append(
                VisualSceneCoverage(
                    scene_id=scene_id,
                    start_ms=int(candidate["start_ms"]),
                    end_ms=int(candidate["end_ms"]),
                    status="missing",
                    reason="No validated visual observation was returned for this scene.",
                )
            )
        elif observation.confidence < LOW_CONFIDENCE_THRESHOLD:
            coverage.append(
                VisualSceneCoverage(
                    scene_id=scene_id,
                    start_ms=int(candidate["start_ms"]),
                    end_ms=int(candidate["end_ms"]),
                    status="low_confidence",
                    evidence_id=observation.evidence_id,
                    reason=observation.missing_reason
                    or "Visual observation confidence is below the review threshold.",
                )
            )
        else:
            coverage.append(
                VisualSceneCoverage(
                    scene_id=scene_id,
                    start_ms=int(candidate["start_ms"]),
                    end_ms=int(candidate["end_ms"]),
                    status="observed",
                    evidence_id=observation.evidence_id,
                )
            )
    return NormalizedVisualScenes(
        observations=observations, coverage=coverage, dropped_items=dropped
    )


# --------------------------------------------------------------------------- N23
IssueSeverity = Literal["critical", "major", "minor"]
IssueCategory = Literal[
    "source_language_leakage",
    "caption_error",
    "claim_mismatch",
    "brand",
    "cultural",
    "visual",
    "audio",
    "unjustified_change",
    "replacement_defect",
]
_SEVERITIES: set[str] = {"critical", "major", "minor"}
_CATEGORIES: set[str] = {
    "source_language_leakage",
    "caption_error",
    "claim_mismatch",
    "brand",
    "cultural",
    "visual",
    "audio",
    "unjustified_change",
    "replacement_defect",
}


class WireRenderIssue(BaseModel):
    time_ms: int | None = None
    end_ms: int | None = None
    severity: str
    category: str
    description: str
    evidence: str | None = None
    recommended_action: str | None = None
    confidence: float


class WireRenderReview(BaseModel):
    observed_language: str | None = None
    summary: str
    issues: list[WireRenderIssue]


class RenderReviewIssue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    time_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, ge=0)
    severity: IssueSeverity
    category: IssueCategory
    description: str = Field(min_length=1, max_length=3000)
    evidence: str | None = Field(default=None, max_length=2000)
    recommended_action: str | None = Field(default=None, max_length=2000)
    confidence: float = Field(ge=0.0, le=1.0)


class NormalizedRenderReview(BaseModel):
    status: Literal["issues_found", "review_required"]
    observed_language: str | None
    summary: str
    issues: list[RenderReviewIssue]
    warnings: list[str]
    advisory_only: Literal[True] = True


# C4: N23 category -> resolver (N24) issue code. Categories not listed keep
# their own name as the code.
RESOLVER_CODE_BY_CATEGORY: dict[str, str] = {
    "replacement_defect": "source_text_visible",
}
_RESOLVER_SEVERITY: dict[str, str] = {
    # N23 is advisory: nothing is sent to N24 as ``critical``.
    "critical": "warning",
    "major": "warning",
    "minor": "info",
}


def to_resolver_issue(issue: RenderReviewIssue) -> dict[str, Any]:
    """Map a rich N23 issue to the ``SemanticReviewIssue`` shape N24 validates (C4)."""
    if issue.confidence >= 0.8:
        confidence = "high"
    elif issue.confidence >= 0.5:
        confidence = "medium"
    else:
        confidence = "low"
    return {
        "code": RESOLVER_CODE_BY_CATEGORY.get(issue.category, issue.category),
        "severity": _RESOLVER_SEVERITY[issue.severity],
        "description": issue.description,
        "confidence": confidence,
        "frame_timestamp_ms": issue.time_ms,
        "scene_index": None,
        "evidence": issue.evidence,
        "recommended_action": issue.recommended_action,
    }


def normalize_render_review(
    wire: WireRenderReview, *, duration_ms: int | None
) -> NormalizedRenderReview:
    dropped = 0
    issues: list[RenderReviewIssue] = []
    for raw in wire.issues[:_MAX_ISSUES]:
        severity = raw.severity.strip().lower()
        category = raw.category.strip().lower()
        description = raw.description.strip()
        if (
            severity not in _SEVERITIES
            or category not in _CATEGORIES
            or not description
        ):
            dropped += 1
            continue
        time_ms = raw.time_ms if raw.time_ms is not None and raw.time_ms >= 0 else None
        if time_ms is not None and duration_ms and time_ms > duration_ms:
            time_ms = None
        end_ms = raw.end_ms if time_ms is not None and raw.end_ms else None
        if end_ms is not None and (end_ms < (time_ms or 0)):
            end_ms = None
        issues.append(
            RenderReviewIssue(
                time_ms=time_ms,
                end_ms=end_ms,
                severity=cast(IssueSeverity, severity),
                category=cast(IssueCategory, category),
                description=description[:3000],
                evidence=(raw.evidence or "").strip()[:2000] or None,
                recommended_action=(raw.recommended_action or "").strip()[:2000]
                or None,
                confidence=_clamp01(raw.confidence),
            )
        )
    order = {"critical": 0, "major": 1, "minor": 2}
    issues.sort(key=lambda i: (order[i.severity], i.time_ms or 0))
    warnings = [
        "Automated semantic review is advisory; human review is still required."
    ]
    if dropped:
        warnings.append(f"{dropped} reviewer issue(s) dropped as invalid.")
    return NormalizedRenderReview(
        # Mirrors Alex's N23 rule: "no issues" never certifies a render as clear.
        status="issues_found" if issues else "review_required",
        observed_language=_lang(wire.observed_language),
        summary=wire.summary.strip()[:2000],
        issues=issues,
        warnings=warnings,
    )
