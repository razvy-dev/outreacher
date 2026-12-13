"""Defensive readers for the upstream payloads the creative nodes consume.

Every reader works only from ``state["node_outputs"]`` / ``generation_input``
and degrades to ``None``/empty values when an upstream node is missing,
unavailable or still evolving its payload shape.
"""

from __future__ import annotations

import json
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
from app.infrastructure.workflows.campaign_generation.media_analysis.contracts import (
    VisualSceneCoverage,
    VisualSceneObservation,
    indexed_scene_candidates,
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


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def offer_text(value: Any) -> str:
    """Stable text form for immutable offer facts (dicts keep boundary fields)."""
    if isinstance(value, dict):
        parts: list[str] = []
        for key in (
            "price",
            "currency",
            "effective_dates",
            "start_date",
            "end_date",
            "eligibility",
            "availability",
            "territory",
            "shipping",
            "guarantee",
            "cta",
            "landing_page",
            "url",
        ):
            item = value.get(key)
            if item not in (None, "", [], {}):
                parts.append(f"{key}: {item}")
        if parts:
            return "; ".join(parts)
    return " ".join(str(value or "").split())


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
    indexed = indexed_scene_candidates(raw_scenes, duration_ms=duration)
    if not isinstance(raw_scenes, list) or not raw_scenes:
        warnings.append(
            "No usable scene candidates; the whole source is treated as one scene."
        )
    scenes: list[SourceScene] = []
    for item in indexed:
        start, end = int(item["start_ms"]), int(item["end_ms"])
        scenes.append(
            SourceScene(
                scene_id=str(item["scene_id"]),
                source_asset_id=asset_id,
                source_start_ms=start,
                source_end_ms=end,
                representative_frame_ms=(
                    _int(item.get("representative_frame_ms")) or (start + end) // 2
                ),
            )
        )
    return SourceMedia(asset_id, duration, scenes, warnings)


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
    visual_observations: list[VisualSceneObservation] = field(default_factory=list)
    visual_coverage: list[VisualSceneCoverage] = field(default_factory=list)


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
    visual_observations: list[VisualSceneObservation] = []
    raw_visual = n03.get("visual_scene_observations") or []
    for item in raw_visual if isinstance(raw_visual, list) else []:
        try:
            visual_observations.append(VisualSceneObservation.model_validate(item))
        except ValueError:
            continue
    visual_coverage: list[VisualSceneCoverage] = []
    raw_coverage = n03.get("visual_scene_coverage") or []
    for item in raw_coverage if isinstance(raw_coverage, list) else []:
        try:
            visual_coverage.append(VisualSceneCoverage.model_validate(item))
        except ValueError:
            continue
    if not visual_coverage:
        # Older N03 versions predate the visual contract. Do not let that look
        # like empty evidence: expose every N02 scene as explicitly missing.
        n02 = output(state, "N02")
        duration = _int(n02.get("duration_ms"))
        indexed = indexed_scene_candidates(
            n02.get("scene_candidates") or n02.get("scenes") or [],
            duration_ms=duration,
        )
        by_scene = {item.scene_id: item for item in visual_observations}
        for item in indexed:
            scene_id = str(item["scene_id"])
            observation = by_scene.get(scene_id)
            if observation is None:
                visual_coverage.append(
                    VisualSceneCoverage(
                        scene_id=scene_id,
                        start_ms=int(item["start_ms"]),
                        end_ms=int(item["end_ms"]),
                        status="missing",
                        reason="N03 did not persist visual evidence for this scene.",
                    )
                )
            else:
                low = observation.confidence < 0.65
                visual_coverage.append(
                    VisualSceneCoverage(
                        scene_id=scene_id,
                        start_ms=int(item["start_ms"]),
                        end_ms=int(item["end_ms"]),
                        status="low_confidence" if low else "observed",
                        evidence_id=observation.evidence_id,
                        reason=(
                            observation.missing_reason
                            or "Visual observation confidence is below the review threshold."
                            if low
                            else None
                        ),
                    )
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
        visual_observations=visual_observations[:120],
        visual_coverage=visual_coverage[:120],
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
    constraints: list[dict[str, Any]] = field(default_factory=list)


def read_placement(state: CampaignGenerationState) -> PlacementContext:
    n11 = output(state, "N11")
    status = str(n11.get("status") or "unavailable")
    zones: list[NormalizedBox] = []
    constraints = n11.get("constraints")
    rule_dicts = (
        [
            dict(constraint)
            for constraint in constraints
            if isinstance(constraint, dict)
        ][:50]
        if isinstance(constraints, list)
        else []
    )
    for constraint in rule_dicts:
        raw = constraint.get("safe_zone")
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
        constraints=rule_dicts,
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


# ------------------------------------------------------------- campaign context
@dataclass(frozen=True)
class CampaignCreativeContext:
    """Best-effort consumer view of Prompt 1's immutable campaign brief.

    The current checkout predates that shared contract, so this reader accepts
    the agreed shapes where present (direct fields or nested context mappings in
    N01/N05-style artifacts) and otherwise keeps the absence explicit. It never
    upgrades retrieval results or product descriptions into approved claims.
    """

    audience: Any = None
    offer: Any = None
    approved_claims: list[dict[str, Any]] = field(default_factory=list)
    proof: list[Any] = field(default_factory=list)
    brand_examples: list[dict[str, Any]] = field(default_factory=list)
    placement_selection: dict[str, Any] = field(default_factory=dict)
    unknowns: list[str] = field(default_factory=list)
    source_nodes: list[str] = field(default_factory=list)

    @property
    def claim_ids(self) -> list[str]:
        return [str(item["id"]) for item in self.approved_claims if item.get("id")]

    @property
    def claim_qualifiers(self) -> dict[str, str]:
        return {
            str(item["id"]): str(item["qualifier"])
            for item in self.approved_claims
            if item.get("id") and item.get("qualifier")
        }


def _first_value(mapping: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        value = mapping.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def _claim(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    status = str(
        item.get("approval_status") or item.get("status") or "approved"
    ).casefold()
    if status in {"rejected", "unapproved", "pending", "prohibited"}:
        return None
    claim_id = item.get("id") or item.get("claim_id") or item.get("key")
    if not claim_id:
        return None
    qualifier = (
        item.get("qualifier")
        or item.get("qualifiers")
        or item.get("conditions")
        or item.get("limitations")
        or item.get("validity")
    )
    if isinstance(qualifier, list):
        qualifier = "; ".join(str(part) for part in qualifier if part)
    statement = item.get("statement") or item.get("claim") or item.get("text")
    return {
        "id": str(claim_id)[:128],
        "statement": str(statement)[:1000] if statement else None,
        "qualifier": str(qualifier)[:1000] if qualifier else None,
        "source": item.get("source") or item.get("evidence_id"),
        "approval_version": item.get("approval_version") or item.get("version"),
    }


def read_campaign_creative_context(
    state: CampaignGenerationState,
) -> CampaignCreativeContext:
    generation_input = state.get("generation_input")
    mappings: list[tuple[str, dict[str, Any]]] = []
    for attr in (
        "immutable_campaign_context",
        "campaign_context",
        "campaign_brief",
        "frozen_brief",
    ):
        value = getattr(generation_input, attr, None)
        if isinstance(value, dict):
            mappings.append(("generation_input", value))
    # Prompt 1's shared contract is not merged yet. Consume only payloads that
    # explicitly identify themselves as immutable campaign context; never infer
    # approved claims from retrieval or strategy artifacts by field name alone.
    for node_id, payload in outputs(state).items():
        for marker in (
            "immutable_campaign_context",
            "frozen_campaign_brief",
            "campaign_brief",
        ):
            child = payload.get(marker)
            if isinstance(child, dict):
                mappings.append((node_id, child))
        if payload.get("context_kind") == "immutable_campaign_context":
            mappings.append((node_id, payload))

    def first(keys: tuple[str, ...]) -> tuple[Any, list[str]]:
        for node, mapping in mappings:
            value = _first_value(mapping, keys)
            if value is not None:
                return value, [node]
        return None, []

    audience, audience_sources = first(
        ("campaign_audience", "audience_selection", "intended_audience", "audience")
    )
    offer, offer_sources = first(
        ("offer_facts", "campaign_offer", "offer", "approved_offer_cta")
    )
    raw_claims, claim_sources = first(("approved_claims", "proof_claims", "claims"))
    proof, proof_sources = first(("proof_records", "proof", "approved_proof"))
    examples, example_sources = first(("brand_examples", "creative_examples"))
    placement, placement_sources = first(
        ("placement_selection", "placement_preferences", "placement")
    )

    claims = [
        claim
        for claim in (_claim(item) for item in as_list(raw_claims))
        if claim is not None
    ][:100]
    proof_items = as_list(proof)[:100]
    brand_examples = [
        dict(item) for item in as_list(examples) if isinstance(item, dict)
    ][:100]
    unknowns: list[str] = []
    if audience is None:
        unknowns.append("immutable audience unavailable")
    if offer is None or str(offer).casefold().startswith("unknown"):
        unknowns.append("exact offer facts unavailable")
    if not claims:
        unknowns.append("approved claim records unavailable")
    if not brand_examples:
        unknowns.append("brand examples unavailable")

    def jsonable(value: Any) -> Any:
        return json.loads(json.dumps(value, default=str))

    return CampaignCreativeContext(
        audience=jsonable(audience),
        offer=jsonable(offer),
        approved_claims=jsonable(claims),
        proof=jsonable(proof_items),
        brand_examples=jsonable(brand_examples),
        placement_selection=jsonable(placement) if isinstance(placement, dict) else {},
        unknowns=unknowns,
        source_nodes=list(
            dict.fromkeys(
                [
                    *audience_sources,
                    *offer_sources,
                    *claim_sources,
                    *proof_sources,
                    *example_sources,
                    *placement_sources,
                ]
            )
        ),
    )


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
