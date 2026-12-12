"""Wire (provider) and persisted payload contracts for N02/N03/N23.

Wire models are deliberately loose (plain types, no numeric bounds) so the
provider JSON schema is accepted; ``normalize_*`` functions then clamp/drop
invalid items into the strict persisted models (Alex's N03 ``SpeechSpan`` /
``TextBox`` / ``TranscriptOcrResult`` are reused as the core of N03).
"""

from __future__ import annotations

import re
from typing import Literal, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError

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


# --------------------------------------------------------------------------- N03
class WireSpeechSegment(BaseModel):
    start_ms: int
    end_ms: int
    text: str
    language: str | None = None
    confidence: float
    unintelligible: bool = False


class WireOnScreenText(BaseModel):
    text: str
    start_ms: int
    end_ms: int
    x: float
    y: float
    width: float
    height: float
    confidence: float


class WireTranscriptOcr(BaseModel):
    detected_language: str | None = None
    speech_present: bool
    music_present: bool
    speech_segments: list[WireSpeechSegment]
    on_screen_text: list[WireOnScreenText]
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


class NormalizedTranscriptOcr(BaseModel):
    core: TranscriptOcrResult
    speech_segments: list[SpeechSegment]
    speech_present: bool
    music_present: bool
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
                )
            )
        except ValidationError:
            dropped += 1
    segments.sort(key=lambda s: (s.start_ms, s.end_ms))

    boxes: list[TextBox] = []
    for item in wire.on_screen_text[:_MAX_TEXT]:
        start, end = _bounds(item.start_ms, item.end_ms, duration_ms)
        text = item.text.strip()
        x, y = _clamp01(item.x), _clamp01(item.y)
        width = min(_clamp01(item.width), 1.0 - x)
        height = min(_clamp01(item.height), 1.0 - y)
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

    spans = [
        SpeechSpan(
            start_ms=s.start_ms, end_ms=s.end_ms, text=s.text, confidence=s.confidence
        )
        for s in segments
    ]
    low = [span for span, seg in zip(spans, segments, strict=True) if seg.needs_review]
    warnings: list[str] = []
    if dropped:
        warnings.append(f"{dropped} provider item(s) dropped as invalid.")
    if wire.speech_present and not spans:
        warnings.append("Speech reported present but no valid segments returned.")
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
        speech_present=wire.speech_present,
        music_present=wire.music_present,
        dropped_items=dropped,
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
