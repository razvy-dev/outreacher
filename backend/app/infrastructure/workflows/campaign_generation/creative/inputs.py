"""Defensive readers for the upstream payloads the creative nodes consume.

Every reader works only from ``state["node_outputs"]`` / ``generation_input``
and degrades to ``None``/empty values when an upstream node is missing,
unavailable or still evolving its payload shape.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from app.infrastructure.workflows.campaign_generation.artifacts import (
    NormalizedBox,
    canonical_hash,
)
from app.infrastructure.workflows.campaign_generation.creative.timing import (
    VoiceoverBudget,
    planned_output_ms,
    voiceover_budget,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_video_edit import (
    SourceScene,
)
from app.infrastructure.workflows.campaign_generation.nodes.research_contracts import (
    StrategyResult,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

# Conservative 9:16 text area used whenever N11 has no verified safe zone.
CONSERVATIVE_SAFE_ZONE = NormalizedBox(x=0.08, y=0.15, width=0.84, height=0.63)
_MIN_SCENE_MS = 200


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def outputs(state: CampaignGenerationState) -> dict[str, dict[str, Any]]:
    return state.get("node_outputs") or {}


def output(state: CampaignGenerationState, node_id: str) -> dict[str, Any]:
    value = outputs(state).get(node_id)
    return value if isinstance(value, dict) else {}


def artifact_id(state: CampaignGenerationState, node_id: str) -> UUID | None:
    value = (state.get("workflow_artifact_ids") or {}).get(node_id)
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except ValueError:
        return None


def _int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value))
    return None


def _uuid(value: Any) -> UUID | None:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value)) if value else None
    except ValueError:
        return None


# --------------------------------------------------------------------------- N02
@dataclass(frozen=True)
class SourceMedia:
    source_asset_id: UUID
    duration_ms: int
    scenes: list[SourceScene]
    warnings: list[str] = field(default_factory=list)


def read_source_media(state: CampaignGenerationState) -> SourceMedia | None:
    n02 = output(state, "N02")
    if not n02 or n02.get("status") == "unavailable":
        return None
    probe = as_dict(n02.get("probe"))
    asset_id = _uuid(n02.get("source_asset_id") or probe.get("source_asset_id"))
    duration = _int(n02.get("duration_ms")) or _int(probe.get("duration_ms"))
    if asset_id is None or not duration or duration <= 0:
        return None
    raw_scenes = n02.get("scene_candidates") or n02.get("scenes") or []
    warnings: list[str] = []
    spans: list[tuple[str | None, int, int]] = []
    if isinstance(raw_scenes, list):
        for item in raw_scenes:
            if not isinstance(item, dict):
                continue
            start = _int(item.get("start_ms"))
            end = _int(item.get("end_ms"))
            if start is None or end is None:
                continue
            start, end = max(0, start), min(duration, end)
            if end - start < _MIN_SCENE_MS:
                continue
            raw_id = item.get("scene_id")
            spans.append((str(raw_id)[:128] if raw_id else None, start, end))
    spans.sort(key=lambda span: span[1])
    if not spans:
        warnings.append(
            "No usable scene candidates; the whole source is treated as one scene."
        )
        spans = [(None, 0, duration)]
    scenes: list[SourceScene] = []
    seen: set[str] = set()
    for index, (raw_id, start, end) in enumerate(spans, start=1):
        scene_id = raw_id if raw_id and raw_id not in seen else f"scene-{index}"
        seen.add(scene_id)
        scenes.append(
            SourceScene(
                scene_id=scene_id,
                source_asset_id=asset_id,
                source_start_ms=start,
                source_end_ms=end,
                representative_frame_ms=(start + end) // 2,
            )
        )
    return SourceMedia(asset_id, duration, scenes[:120], warnings)


# --------------------------------------------------------------------------- N03
@dataclass(frozen=True)
class SourceText:
    speech: list[dict[str, Any]]
    on_screen: list[dict[str, Any]]
    detected_language: str | None
    available: bool
    # N03 audio flags/notes (e.g. "Concert performance audio with vocals").
    music_present: bool | None = None
    speech_present: bool | None = None
    notes: list[str] = field(default_factory=list)
    lyrics_present: bool = False


def _box(item: dict[str, Any]) -> dict[str, float] | None:
    nested = item.get("box")
    raw: dict[str, Any] = nested if isinstance(nested, dict) else item
    try:
        box = NormalizedBox(
            x=float(raw["x"]),
            y=float(raw["y"]),
            width=float(raw["width"]),
            height=float(raw["height"]),
        )
    except KeyError, TypeError, ValueError:
        return None
    return box.model_dump()


def read_source_text(state: CampaignGenerationState) -> SourceText:
    n03 = output(state, "N03")
    if not n03 or n03.get("status") == "unavailable":
        return SourceText([], [], None, False)
    speech: list[dict[str, Any]] = []
    raw_speech = n03.get("speech_segments") or n03.get("transcript") or []
    for item in raw_speech if isinstance(raw_speech, list) else []:
        if not isinstance(item, dict) or not str(item.get("text") or "").strip():
            continue
        start, end = _int(item.get("start_ms")), _int(item.get("end_ms"))
        if start is None or end is None or end <= start:
            continue
        speech.append(
            {
                "evidence_id": f"tr-{len(speech) + 1}",
                "text": str(item["text"]).strip()[:2000],
                "start_ms": start,
                "end_ms": end,
                "language": item.get("language"),
                "confidence": item.get("confidence"),
                # N03 v1.1: direct_address | dialogue | singing | unknown.
                "speech_kind": item.get("speech_kind")
                if item.get("speech_kind")
                in ("direct_address", "dialogue", "singing", "unknown")
                else "unknown",
            }
        )
    on_screen: list[dict[str, Any]] = []
    raw_text = n03.get("on_screen_text") or []
    for item in raw_text if isinstance(raw_text, list) else []:
        if not isinstance(item, dict) or not str(item.get("text") or "").strip():
            continue
        start, end = _int(item.get("start_ms")), _int(item.get("end_ms"))
        if start is None or end is None or end <= start:
            continue
        on_screen.append(
            {
                "evidence_id": f"ocr-{len(on_screen) + 1}",
                "text": str(item["text"]).strip()[:2000],
                "start_ms": start,
                "end_ms": end,
                "box": _box(item),
            }
        )
    language = n03.get("detected_language")
    flags = {
        key: n03.get(key) if isinstance(n03.get(key), bool) else None
        for key in ("music_present", "speech_present")
    }
    return SourceText(
        speech[:500],
        on_screen[:500],
        str(language)[:8] if language else None,
        True,
        music_present=flags["music_present"],
        speech_present=flags["speech_present"],
        notes=[str(item)[:300] for item in as_list(n03.get("warnings"))[:20]],
        lyrics_present=n03.get("lyrics_present") is True,
    )


# --------------------------------------------------------------------------- N12
@dataclass(frozen=True)
class ApprovedStrategy:
    result: StrategyResult
    artifact_id: UUID
    payload_hash: str
    # True when N12 reported insufficient evidence and a human approved that
    # exact version at N13: downstream copy stays within the strategy's
    # conservative, evidence-backed claims.
    conservative: bool = False


def _human_approved(state: CampaignGenerationState, strategy_id: UUID) -> bool:
    gate = output(state, "N13")
    return gate.get("decision") == "approved" and str(
        gate.get("artifact_id") or ""
    ) == str(strategy_id)


def read_strategy(
    state: CampaignGenerationState,
) -> tuple[ApprovedStrategy | None, str | None]:
    """Return the usable N12 strategy or an ``unavailable`` reason code.

    A ``ready`` strategy is usable; an ``insufficient_evidence`` one is usable
    only after a human approved that exact artifact at the N13 strategy gate.
    ``blocked`` never is.
    """
    payload = output(state, "N12")
    if not payload:
        return None, "strategy_missing"
    strategy_id = artifact_id(state, "N12")
    if strategy_id is None:
        return None, "strategy_artifact_id_missing"
    status = payload.get("status")
    conservative = status == "insufficient_evidence" and _human_approved(
        state, strategy_id
    )
    if status != "ready" and not conservative:
        return None, "strategy_not_ready"
    try:
        result = StrategyResult.model_validate(payload)
    except ValueError:
        return None, "strategy_invalid"
    return (
        ApprovedStrategy(result, strategy_id, canonical_hash(payload), conservative),
        None,
    )


# --------------------------------------------------------------------------- N11
@dataclass(frozen=True)
class PlacementContext:
    status: str
    rule_set_version: str | None
    safe_zone: NormalizedBox
    safe_zone_source: str
    min_duration_ms: int | None
    max_duration_ms: int | None


def read_placement(state: CampaignGenerationState) -> PlacementContext:
    n11 = output(state, "N11")
    status = str(n11.get("status") or "unavailable")
    zones: list[NormalizedBox] = []
    constraints = n11.get("constraints")
    for constraint in constraints if isinstance(constraints, list) else []:
        raw = constraint.get("safe_zone") if isinstance(constraint, dict) else None
        if isinstance(raw, dict):
            try:
                zones.append(NormalizedBox.model_validate(raw))
            except ValueError:
                continue
    if status == "verified" and zones:
        zone = max(zones, key=lambda box: box.width * box.height)
        source = "n11_verified"
    else:
        zone = CONSERVATIVE_SAFE_ZONE
        source = "conservative_default"
    version = n11.get("rule_set_version")
    return PlacementContext(
        status=status,
        rule_set_version=str(version)[:64] if version else None,
        safe_zone=zone,
        safe_zone_source=source,
        # Duration limits drive scene dropping, so only verified rules apply.
        min_duration_ms=_int(n11.get("min_duration_ms"))
        if status == "verified"
        else None,
        max_duration_ms=_int(n11.get("max_duration_ms"))
        if status == "verified"
        else None,
    )


def planned_output_for(state: CampaignGenerationState) -> int | None:
    """Target output length of the localized Short (shared by N14 and N15)."""
    media = read_source_media(state)
    if media is None:
        return None
    placement = read_placement(state)
    return planned_output_ms(
        media.duration_ms,
        max_duration_ms=placement.max_duration_ms,
        min_duration_ms=placement.min_duration_ms,
    )


def voiceover_budget_for(
    state: CampaignGenerationState, language_code: str
) -> VoiceoverBudget | None:
    target = planned_output_for(state)
    return voiceover_budget(target, language_code) if target else None


# ----------------------------------------------------------- revision-aware views
def latest_copy_payload(
    state: CampaignGenerationState,
) -> tuple[dict[str, Any], UUID | None]:
    """N14 payload, preferring an N18 revision (state reducer forbids overwriting N14)."""
    n18 = output(state, "N18")
    revised = n18.get("revised_copy")
    if isinstance(revised, dict) and revised:
        return revised, _uuid(n18.get("revised_copy_artifact_id"))
    return output(state, "N14"), artifact_id(state, "N14")


def latest_edit_payload(
    state: CampaignGenerationState,
) -> tuple[dict[str, Any], UUID | None]:
    """N15 payload, preferring an N18 revision (N16/N21 should read through this)."""
    n18 = output(state, "N18")
    revised = n18.get("revised_edit")
    if isinstance(revised, dict) and revised:
        return revised, _uuid(n18.get("revised_edit_artifact_id"))
    return output(state, "N15"), artifact_id(state, "N15")
