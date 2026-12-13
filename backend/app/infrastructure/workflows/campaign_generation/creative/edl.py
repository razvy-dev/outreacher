"""Deterministic edit-plan assembly, EDL conversion and N16-compatible self-check.

The model only chooses scene order, trims, caption text and audio intent; this
module owns every timing value, box coordinate and asset id. The deterministic
post-processing rules (strategy conflicts, caption readability, caption
placement over burned-in source text) live in :mod:`.edit_rules`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
    EditScene,
    NormalizedBox,
    TextReplacement,
)
from app.infrastructure.workflows.campaign_generation.creative.edit_rules import (
    END_CARD_MS,
    MIN_END_CARD_BOX_HEIGHT,
    MIN_SEGMENT_MS,
    Conflict,
    RuleLog,
    Segment,
    StrategyTextRules,
    apply_conflicts,
    box_inside,
    choose_end_card,
    clear_box,
    cover_box,
    default_caption_box,
    detect_strategy_conflicts,
    drop_uncoverable_short_segments,
    end_card_box,
    enforce_caption_timing,
    extend_to_minimum,
    final_caption_check,
    place_captions,
    required_output_ms,
    subtract_span,
    total_ms,
)
from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    PlacementContext,
    SourceMedia,
)
from app.infrastructure.workflows.campaign_generation.creative.llm import (
    EditBriefResponse,
)
from app.infrastructure.workflows.campaign_generation.creative.timing import (
    MAX_CAPTION_CPS,
    MIN_CAPTION_MS,
    MIN_OUTPUT_MS,
    caption_cps,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_video_edit import (
    EditOperation,
    PlannedScene,
    TextOverlay,
    VideoEditPlan,
)

__all__ = [
    "CAPTION_FONT",
    "BuiltPlan",
    "EditRulesInput",
    "box_inside",
    "build_video_edit_plan",
    "default_caption_box",
    "end_card_box",
    "self_check",
    "to_edit_decision_list",
]

CAPTION_FONT = "Inter"
CAPTION_FONT_PX = 54
END_CARD_FONT_PX = 72
MAX_CHANGES = 20
N16_OPERATIONS = frozenset(
    {"keep", "trim", "reorder", "overlay", "caption", "mask", "crop", "end_card"}
)


@dataclass(frozen=True)
class EditRulesInput:
    """Inputs of the deterministic post-processing beyond the model brief."""

    strategy: StrategyTextRules = field(default_factory=StrategyTextRules)
    # Localized hook + caption lines, used to cover off-strategy source text on
    # scenes the model left without a caption.
    fallback_captions: list[str] = field(default_factory=list)
    voiceover_estimated_ms: int | None = None
    target_output_ms: int | None = None
    # False when the source on-screen language already is the target language.
    source_text_needs_cover: bool = True


@dataclass
class BuiltPlan:
    plan: VideoEditPlan
    end_card_index: int | None
    non_translation_changes: list[str]
    warnings: list[str] = field(default_factory=list)
    report: dict[str, Any] = field(default_factory=dict)


def _segments_from_brief(
    brief: EditBriefResponse,
    media: SourceMedia,
    allowed_evidence: set[str],
    warnings: list[str],
) -> list[Segment]:
    scenes = {scene.scene_id: scene for scene in media.scenes}
    segments: list[Segment] = []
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
        segments.append(
            Segment(
                scene,
                start,
                end,
                (choice.caption_text or "").strip() or None,
                choice.mute_audio,
                [item for item in choice.evidence_ids if item in allowed_evidence],
                choice.rationale,
            )
        )
    if not segments:
        warnings.append("Model returned no usable scenes; using the source order.")
        segments = [
            Segment(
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
    return segments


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
    rules: EditRulesInput | None = None,
) -> BuiltPlan:
    rules = rules or EditRulesInput()
    scenes = {scene.scene_id: scene for scene in media.scenes}
    chronological = [scene.scene_id for scene in media.scenes]
    zone = placement.safe_zone
    warnings: list[str] = []
    log = RuleLog()
    segments = _segments_from_brief(brief, media, allowed_evidence, warnings)

    # Respect a verified maximum duration by dropping trailing scenes (end card kept).
    if placement.max_duration_ms:
        budget = placement.max_duration_ms - END_CARD_MS
        running = 0
        kept: list[Segment] = []
        for seg in segments:
            if running + seg.duration > budget and kept:
                warnings.append(
                    "Trailing scenes dropped to fit the verified maximum duration."
                )
                break
            running += seg.duration
            kept.append(seg)
        segments = kept

    # 1. Source on-screen text that contradicts the approved strategy: cut those
    #    frames while the edit stays >= the minimum length, else cover them.
    min_output_ms = max(MIN_OUTPUT_MS, placement.min_duration_ms or 0)
    texts = [item for item in on_screen if item.get("evidence_id")]
    conflicts: list[Conflict] = detect_strategy_conflicts(texts, rules.strategy)
    segments, excluded, cover = apply_conflicts(
        segments, conflicts, min_output_ms=min_output_ms, log=log
    )

    # 2. Local end card: CTA over clean closing frames; drop sequence frames that
    #    would show the same frames twice.
    end_scene, card_start, card_end, moved = choose_end_card(
        scenes.get(brief.end_card_scene_id or ""), segments, media.scenes, excluded
    )
    if moved or (excluded and card_end != end_scene.source_end_ms):
        log.notes.append(
            f"End card uses clean frames {card_start}-{card_end} ms of "
            f"{end_scene.scene_id} (the requested background was missing, too short "
            "or showed cut off-strategy frames)."
        )
    deduped = subtract_span(
        [s for s in segments if s.scene.scene_id == end_scene.scene_id],
        card_start,
        card_end,
    )
    others = [s for s in segments if s.scene.scene_id != end_scene.scene_id]
    if others or deduped:
        if not deduped and any(
            s.scene.scene_id == end_scene.scene_id for s in segments
        ):
            warnings.append(
                f"{end_scene.scene_id} is used only as the end-card background."
            )
        order = {id(s): i for i, s in enumerate(segments)}
        same = iter(deduped)
        rebuilt: list[Segment] = []
        for seg in segments:
            if seg.scene.scene_id != end_scene.scene_id:
                rebuilt.append(seg)
            elif order[id(seg)] == min(
                order[id(s)] for s in segments if s.scene.scene_id == end_scene.scene_id
            ):
                rebuilt.extend(same)
        segments = rebuilt
    card_ms = card_end - card_start

    # 3. Long enough for the localized voiceover; then drop scenes too short to
    #    carry a caption that must hide off-strategy text, and re-extend.
    required_ms = required_output_ms(
        voiceover_ms=rules.voiceover_estimated_ms,
        placement_min_ms=placement.min_duration_ms,
        source_ms=media.duration_ms,
    )
    for _ in range(2):
        extend_to_minimum(
            segments,
            required_ms=required_ms,
            max_ms=placement.max_duration_ms,
            end_card_ms=card_ms,
            excluded=excluded,
            card=(end_scene.scene_id, card_start, card_end),
            log=log,
        )
        before = len(segments)
        segments = drop_uncoverable_short_segments(
            segments, cover, min_output_ms=min_output_ms, end_card_ms=card_ms, log=log
        )
        if len(segments) == before:
            break
    # 5. Caption readability, then placement over burned-in source text.
    enforce_caption_timing(segments, log)
    place_captions(
        segments,
        zone=zone,
        on_screen=texts,
        cover=cover,
        source_text_needs_cover=rules.source_text_needs_cover,
        fallback_captions=[c.strip() for c in rules.fallback_captions if c.strip()],
        log=log,
    )
    final_caption_check(segments, log, texts)

    order_ids = [seg.scene.scene_id for seg in segments]
    source_rank = {scene_id: rank for rank, scene_id in enumerate(chronological)}
    reordered = order_ids != sorted(
        order_ids, key=lambda scene_id: source_rank[scene_id]
    )
    planned: list[PlannedScene] = []
    caption_report: list[dict[str, Any]] = []
    cursor = 0
    covered_source_text = False
    for position, seg in enumerate(segments):
        operation: EditOperation
        overlay = None
        if seg.caption:
            operation = "caption"
            box = seg.box or default_caption_box(zone)
            covered_source_text = covered_source_text or bool(seg.covers)
            overlay = TextOverlay(
                text=seg.caption[:2000],
                language_code=language_code,
                x=box.x,
                y=box.y,
                width=box.width,
                height=box.height,
                font_family=CAPTION_FONT,
                font_size_px=CAPTION_FONT_PX,
                evidence_ids=seg.evidence[:30],
            )
            caption_report.append(
                {
                    "output_index": position,
                    "source_scene_id": seg.scene.scene_id,
                    "source_in_ms": seg.start,
                    "source_out_ms": seg.end,
                    "text": seg.caption,
                    "characters": len(seg.caption.strip()),
                    "duration_ms": seg.duration,
                    "chars_per_second": caption_cps(seg.caption, seg.duration),
                    "within_limits": seg.duration >= MIN_CAPTION_MS
                    and caption_cps(seg.caption, seg.duration) <= MAX_CAPTION_CPS,
                    "box": box.model_dump(mode="json"),
                    "covers_source_text_ids": seg.covers,
                }
            )
        elif reordered and source_rank[seg.scene.scene_id] != position:
            operation = "reorder"
        elif (seg.start, seg.end) != (
            seg.scene.source_start_ms,
            seg.scene.source_end_ms,
        ):
            operation = "trim"
        else:
            operation = "keep"
        planned.append(
            PlannedScene(
                source_scene_id=seg.scene.scene_id,
                source_asset_id=media.source_asset_id,
                source_in_ms=seg.start,
                source_out_ms=seg.end,
                output_start_ms=cursor,
                operation=operation,
                audio_action="mute" if seg.mute else "keep",
                overlay=overlay,
                evidence_ids=seg.evidence[:30],
                rationale=seg.rationale[:2000],
            )
        )
        cursor += seg.duration

    # End card box: over off-strategy text still visible in the card frames.
    card_text = (brief.end_card_text or "").strip() or cta
    card_hits = [
        c for c in cover if c.box and c.start_ms < card_end and c.end_ms > card_start
    ]
    card_box, _ = cover_box(
        zone, [c.box for c in card_hits if c.box], min_height=MIN_END_CARD_BOX_HEIGHT
    )
    if card_box is not None:
        log.notes.append(
            "End-card text placed over off-strategy on-screen "
            f"{card_hits[0].text[:40]!r} in its background frames."
        )
    elif card_hits:
        for c in card_hits:
            log.leak(
                {"evidence_id": c.evidence_id, "text": c.text, "box": c.box},
                len(planned),
                "end_card_cannot_cover",
                True,
            )
    card_box = card_box or end_card_box(zone)
    card_box, card_blocked = clear_box(
        card_box,
        keep=[c.box for c in card_hits if c.box],
        avoid=[
            item
            for item in texts
            if item.get("box")
            and item["start_ms"] < card_end
            and item["end_ms"] > card_start
            and item["evidence_id"] not in {c.evidence_id for c in card_hits}
        ],
    )
    for item in card_blocked:
        log.leak(item, len(planned), "caption_overlaps_uncovered_text", False)
    planned.append(
        PlannedScene(
            source_scene_id=end_scene.scene_id,
            source_asset_id=media.source_asset_id,
            source_in_ms=card_start,
            source_out_ms=card_end,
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
    cursor += card_ms

    leakage = list(log.leakage.values())
    for entry in leakage:
        warnings.append(
            f"Source on-screen text left visible ({entry['reason']}): "
            f"{entry['text'][:60]!r} in output scenes {entry['output_scene_indexes']}"
            + (
                " - contradicts the approved strategy."
                if entry["strategy_conflict"]
                else "."
            )
        )
    warnings.extend(log.warnings)

    # Deterministic decisions first so the model's notes can never truncate them.
    changes = [note[:300] for note in log.notes]
    changes.append(f"Local end card with the target-language CTA: {card_text[:120]}")
    if reordered:
        changes.append(
            f"New hook ordering: opens with {order_ids[0]} instead of {chronological[0]}."
        )
    if covered_source_text:
        changes.append(
            "Source-language burned-in text is covered by localized captions."
        )
    if leakage:
        changes.append(
            f"{len(leakage)} source on-screen text item(s) stay visible; see warnings."
        )
    changes += [
        item.strip()[:300] for item in brief.non_translation_changes if item.strip()
    ]
    changes = list(dict.fromkeys(changes))[:MAX_CHANGES]
    plan = VideoEditPlan(
        strategy_artifact_id=strategy_id,
        copy_artifact_id=copy_artifact_id,
        scenes=planned,
        output_duration_ms=cursor,
        end_card_cta=card_text[:1000],
        non_translation_change="; ".join(changes)[:2000],
        warnings=[*brief.warnings[:20], *warnings][:100],
    )
    report = {
        "caption_rules": {
            "max_chars_per_second": MAX_CAPTION_CPS,
            "min_display_ms": MIN_CAPTION_MS,
        },
        "captions": caption_report,
        "strategy_conflicts": log.conflicts,
        "source_text_leakage": leakage,
        "end_card": {
            "source_scene_id": end_scene.scene_id,
            "source_in_ms": card_start,
            "source_out_ms": card_end,
            "box": card_box.model_dump(mode="json"),
        },
        "output_duration_ms": cursor,
        "minimum_output_ms": min_output_ms,
        "required_output_ms": required_ms,
        "target_output_ms": rules.target_output_ms,
        "voiceover_estimated_ms": rules.voiceover_estimated_ms,
        "edited_total_ms": total_ms(segments, card_ms),
    }
    return BuiltPlan(plan, len(planned) - 1, changes, warnings, report)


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
    text_replacements: list[list[TextReplacement]] | None = None,
) -> EditDecisionList:
    scenes: list[EditScene] = []
    for index, item in enumerate(plan.scenes):
        replacements = (
            text_replacements[index]
            if text_replacements and index < len(text_replacements)
            else []
        )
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
                text_replacements=replacements,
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
        duration = scene.source_out_ms - scene.source_in_ms
        for r in scene.text_replacements:
            if r.end_ms > duration:
                issues.append(
                    f"scene {index}: text replacement {r.evidence_ids} ends after "
                    "the scene"
                )
    cursor = 0
    for index, scene in enumerate(sorted(edl.scenes, key=lambda s: s.output_start_ms)):
        if scene.output_start_ms != cursor:
            issues.append(f"scene {index}: output timeline gap or overlap")
        cursor = max(
            cursor, scene.output_start_ms + scene.source_out_ms - scene.source_in_ms
        )
    # Minimal-change localization (2026-12-13): the source length is kept, so
    # verified min/max durations are reported as N15 warnings, never failures
    # here; no change beyond translation is required.

    expected: list[str] = []
    if any(s.operation in {"overlay", "caption"} for s in edl.scenes):
        expected.append(
            "N16 blocks text overlays until a deterministic font/text-measurement service exists."
        )
    if any(s.text_replacements for s in edl.scenes):
        expected.append(
            "N16/N20 must accept text_replacements (opaque cover + text fitted to "
            "the OCR box by the renderer)."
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
