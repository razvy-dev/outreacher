"""Deterministic edit-plan assembly, EDL conversion and N16-compatible self-check.

The model only chooses scene order, trims, caption text and audio intent; this
module owns every timing value, box coordinate and asset id.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
    EditScene,
    NormalizedBox,
)
from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    PlacementContext,
    SourceMedia,
)
from app.infrastructure.workflows.campaign_generation.creative.llm import (
    EditBriefResponse,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_video_edit import (
    EditOperation,
    PlannedScene,
    SourceScene,
    TextOverlay,
    VideoEditPlan,
)

CAPTION_FONT = "Inter"
CAPTION_FONT_PX = 54
END_CARD_FONT_PX = 72
MIN_SEGMENT_MS = 500
END_CARD_MS = 2500
N16_OPERATIONS = frozenset(
    {"keep", "trim", "reorder", "overlay", "caption", "mask", "crop", "end_card"}
)


def _floor4(value: float) -> float:
    return math.floor(value * 10_000) / 10_000


def _ceil4(value: float) -> float:
    return math.ceil(value * 10_000) / 10_000


def _box_from_edges(x0: float, y0: float, x1: float, y1: float) -> NormalizedBox:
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
    height = min(0.12, zone.height / 3)
    return _box_from_edges(
        zone.x + 0.02,
        zone.y + zone.height - height - 0.02,
        zone.x + zone.width - 0.02,
        zone.y + zone.height - 0.02,
    )


def end_card_box(zone: NormalizedBox) -> NormalizedBox:
    height = min(0.2, zone.height / 2)
    top = zone.y + (zone.height - height) / 2
    return _box_from_edges(zone.x + 0.03, top, zone.x + zone.width - 0.03, top + height)


def caption_box_for(
    zone: NormalizedBox, start_ms: int, end_ms: int, on_screen: list[dict[str, Any]]
) -> tuple[NormalizedBox, bool]:
    """Cover burned-in source text when its box lies in the safe zone, else lower band."""
    for item in on_screen:
        box = item.get("box")
        if (
            not isinstance(box, dict)
            or item["end_ms"] <= start_ms
            or item["start_ms"] >= end_ms
        ):
            continue
        x0 = max(zone.x, box["x"] - 0.01)
        y0 = max(zone.y, box["y"] - 0.01)
        x1 = min(zone.x + zone.width, box["x"] + box["width"] + 0.01)
        y1 = min(zone.y + zone.height, box["y"] + box["height"] + 0.01)
        if x1 - x0 >= 0.3 and y1 - y0 >= 0.04:
            return _box_from_edges(x0, y0, x1, y1), True
    return default_caption_box(zone), False


@dataclass
class BuiltPlan:
    plan: VideoEditPlan
    end_card_index: int | None
    non_translation_changes: list[str]
    warnings: list[str] = field(default_factory=list)


def build_video_edit_plan(
    brief: EditBriefResponse,
    *,
    media: SourceMedia,
    placement: PlacementContext,
    language_code: str,
    cta: str,
    strategy_id: UUID,
    copy_artifact_id: UUID,
    allowed_evidence: set[str],
    on_screen: list[dict[str, Any]],
) -> BuiltPlan:
    scenes = {scene.scene_id: scene for scene in media.scenes}
    chronological = [scene.scene_id for scene in media.scenes]
    zone = placement.safe_zone
    warnings: list[str] = []
    chosen: list[tuple[SourceScene, int, int, str | None, bool, list[str], str]] = []
    seen: set[str] = set()
    for choice in brief.sequence:
        scene = scenes.get(choice.scene_id)
        if scene is None or choice.scene_id in seen:
            warnings.append(
                f"Ignored unknown or repeated scene id {choice.scene_id[:40]!r}."
            )
            continue
        seen.add(choice.scene_id)
        start = max(scene.source_start_ms, choice.source_in_ms or scene.source_start_ms)
        end = min(scene.source_end_ms, choice.source_out_ms or scene.source_end_ms)
        if end - start < MIN_SEGMENT_MS:
            start, end = scene.source_start_ms, scene.source_end_ms
        caption = (choice.caption_text or "").strip() or None
        evidence = [item for item in choice.evidence_ids if item in allowed_evidence]
        chosen.append(
            (scene, start, end, caption, choice.mute_audio, evidence, choice.rationale)
        )
    if not chosen:
        warnings.append("Model returned no usable scenes; using the source order.")
        chosen = [
            (
                s,
                s.source_start_ms,
                s.source_end_ms,
                None,
                False,
                [],
                "Source order fallback.",
            )
            for s in media.scenes
        ]

    # Respect a verified maximum duration by dropping trailing scenes (end card kept).
    if placement.max_duration_ms:
        budget = placement.max_duration_ms - END_CARD_MS
        total = 0
        kept: list[tuple[SourceScene, int, int, str | None, bool, list[str], str]] = []
        for item in chosen:
            if total + (item[2] - item[1]) > budget and kept:
                warnings.append(
                    "Trailing scenes dropped to fit the verified maximum duration."
                )
                break
            total += item[2] - item[1]
            kept.append(item)
        chosen = kept

    # Local end card: CTA over the closing frames of the chosen scene. Trim or drop
    # sequence items that would show the same frames twice.
    end_scene = scenes.get(brief.end_card_scene_id or "") or chosen[-1][0]
    card_start = max(end_scene.source_start_ms, end_scene.source_end_ms - END_CARD_MS)
    deduped = []
    for item in chosen:
        scene, start, end = item[0], item[1], item[2]
        if scene.scene_id == end_scene.scene_id and end > card_start:
            if card_start - start >= MIN_SEGMENT_MS:
                item = (scene, start, card_start, *item[3:])
            elif len(chosen) > 1:
                warnings.append(
                    f"{scene.scene_id} is used only as the end-card background."
                )
                continue
        deduped.append(item)
    chosen = deduped

    order = [item[0].scene_id for item in chosen]
    source_rank = {scene_id: rank for rank, scene_id in enumerate(chronological)}
    reordered = order != sorted(order, key=lambda scene_id: source_rank[scene_id])
    planned: list[PlannedScene] = []
    cursor = 0
    covered_source_text = False
    for position, (scene, start, end, caption, mute, evidence, rationale) in enumerate(
        chosen
    ):
        operation: EditOperation
        overlay = None
        if caption:
            operation = "caption"
            box, covers = caption_box_for(zone, start, end, on_screen)
            covered_source_text = covered_source_text or covers
            overlay = TextOverlay(
                text=caption[:2000],
                language_code=language_code,
                x=box.x,
                y=box.y,
                width=box.width,
                height=box.height,
                font_family=CAPTION_FONT,
                font_size_px=CAPTION_FONT_PX,
                evidence_ids=evidence[:30],
            )
        elif reordered and source_rank[scene.scene_id] != position:
            operation = "reorder"
        elif (start, end) != (scene.source_start_ms, scene.source_end_ms):
            operation = "trim"
        else:
            operation = "keep"
        planned.append(
            PlannedScene(
                source_scene_id=scene.scene_id,
                source_asset_id=media.source_asset_id,
                source_in_ms=start,
                source_out_ms=end,
                output_start_ms=cursor,
                operation=operation,
                audio_action="mute" if mute else "keep",
                overlay=overlay,
                evidence_ids=evidence[:30],
                rationale=rationale[:2000],
            )
        )
        cursor += end - start

    card_text = (brief.end_card_text or "").strip() or cta
    card_box = end_card_box(zone)
    planned.append(
        PlannedScene(
            source_scene_id=end_scene.scene_id,
            source_asset_id=media.source_asset_id,
            source_in_ms=card_start,
            source_out_ms=end_scene.source_end_ms,
            output_start_ms=cursor,
            operation="overlay",
            audio_action="keep",
            overlay=TextOverlay(
                text=card_text[:2000],
                language_code=language_code,
                x=card_box.x,
                y=card_box.y,
                width=card_box.width,
                height=card_box.height,
                font_family=CAPTION_FONT,
                font_size_px=END_CARD_FONT_PX,
            ),
            rationale="Local end card carrying the approved target-language CTA.",
        )
    )
    cursor += end_scene.source_end_ms - card_start

    changes = [
        item.strip()[:300] for item in brief.non_translation_changes if item.strip()
    ]
    changes.append(f"Local end card with the target-language CTA: {card_text[:120]}")
    if reordered:
        changes.append(
            f"New hook ordering: opens with {order[0]} instead of {chronological[0]}."
        )
    if covered_source_text:
        changes.append(
            "Source-language burned-in text is covered by localized captions."
        )
    changes = list(dict.fromkeys(changes))[:10]
    plan = VideoEditPlan(
        strategy_artifact_id=strategy_id,
        copy_artifact_id=copy_artifact_id,
        scenes=planned,
        output_duration_ms=cursor,
        end_card_cta=card_text[:1000],
        non_translation_change="; ".join(changes)[:2000],
        warnings=[*brief.warnings[:20], *warnings][:100],
    )
    return BuiltPlan(plan, len(planned) - 1, changes, warnings)


_OPERATION_MAP: dict[
    str, Literal["keep", "trim", "reorder", "overlay", "caption", "crop"]
] = {
    "keep": "keep",
    "trim": "trim",
    "reorder": "reorder",
    "overlay": "overlay",
    "caption": "caption",
    "mask_crop": "crop",
}


def to_edit_decision_list(
    plan: VideoEditPlan,
    *,
    end_card_index: int | None,
    placement: PlacementContext,
    cta: str,
) -> EditDecisionList:
    scenes: list[EditScene] = []
    for index, item in enumerate(plan.scenes):
        box = (
            NormalizedBox(
                x=item.overlay.x,
                y=item.overlay.y,
                width=item.overlay.width,
                height=item.overlay.height,
            )
            if item.overlay
            else None
        )
        scenes.append(
            EditScene(
                source_asset_id=item.source_asset_id,
                source_in_ms=item.source_in_ms,
                source_out_ms=item.source_out_ms,
                output_start_ms=item.output_start_ms,
                operation="end_card"
                if index == end_card_index
                else _OPERATION_MAP[item.operation],
                overlay_text=item.overlay.text if item.overlay else None,
                overlay_box=box,
                audio_action=item.audio_action,
                evidence_ids=item.evidence_ids,
                rationale=item.rationale,
            )
        )
    edl = EditDecisionList(
        strategy_id=plan.strategy_artifact_id,
        placement_rule_version=placement.rule_set_version,
        scenes=scenes,
        approved_cta=cta[:1000],
    )
    # Round-trip through JSON exactly as N16 / N21 will read it.
    return EditDecisionList.model_validate(edl.model_dump(mode="json"))


class EdlSelfCheck(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    passed: bool
    issues: list[str] = Field(default_factory=list)
    expected_n16_blockers: list[str] = Field(default_factory=list)
    output_duration_ms: int
    operations: dict[str, int]


def self_check(
    edl: EditDecisionList,
    *,
    media: SourceMedia,
    placement: PlacementContext,
) -> EdlSelfCheck:
    """Mirror the N16 checks that N15 controls; report the ones it cannot satisfy."""
    issues: list[str] = []
    operations: dict[str, int] = {}
    for index, scene in enumerate(edl.scenes):
        operations[scene.operation] = operations.get(scene.operation, 0) + 1
        if scene.operation not in N16_OPERATIONS:
            issues.append(f"scene {index}: unsupported operation {scene.operation}")
        if scene.source_asset_id != media.source_asset_id:
            issues.append(f"scene {index}: asset is not the inspected source asset")
        if scene.source_out_ms > media.duration_ms:
            issues.append(f"scene {index}: source range exceeds the source duration")
        if scene.audio_action == "unknown":
            issues.append(f"scene {index}: audio action is unknown")
        if scene.operation in {"overlay", "caption", "end_card"}:
            if not scene.overlay_text or scene.overlay_box is None:
                issues.append(f"scene {index}: text operation lacks text or box")
            elif not box_inside(scene.overlay_box, placement.safe_zone):
                issues.append(f"scene {index}: text box is outside the safe zone")
    cursor = 0
    for index, scene in enumerate(sorted(edl.scenes, key=lambda s: s.output_start_ms)):
        if scene.output_start_ms != cursor:
            issues.append(f"scene {index}: output timeline gap or overlap")
        cursor = max(
            cursor, scene.output_start_ms + scene.source_out_ms - scene.source_in_ms
        )
    if placement.min_duration_ms and cursor < placement.min_duration_ms:
        issues.append("output is shorter than the verified minimum duration")
    if placement.max_duration_ms and cursor > placement.max_duration_ms:
        issues.append("output is longer than the verified maximum duration")
    if (
        not any(s.operation == "end_card" for s in edl.scenes)
        and operations.get("reorder", 0) == 0
    ):
        issues.append("no non-translation change (end card or reorder) present")

    expected: list[str] = []
    if any(s.operation in {"overlay", "caption"} for s in edl.scenes):
        expected.append(
            "N16 blocks text overlays until a deterministic font/text-measurement service exists."
        )
    if placement.status != "verified":
        expected.append(
            "N11 placement rules are not verified; N16 will block placement readiness."
        )
    elif placement.safe_zone_source != "n11_verified":
        expected.append(
            "N11 has no structured safe zone; N16 cannot check text layout."
        )
    expected.append(
        "N16 also requires N01 rights attestations for the source asset checksum."
    )
    return EdlSelfCheck(
        passed=not issues,
        issues=issues[:100],
        expected_n16_blockers=expected,
        output_duration_ms=cursor,
        operations=operations,
    )
