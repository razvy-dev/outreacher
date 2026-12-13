"""EDL -> MP4 -> private Asset pipeline shared by N21 (compile) and N24 (recompile)."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.core.config import settings
from app.infrastructure.generate_video.runway_aleph import RunwayAlephEditor
from app.infrastructure.generate_video.text_plate import OpenAITextPlateMaker
from app.infrastructure.workflows.campaign_generation.artifacts import EditDecisionList
from app.infrastructure.workflows.campaign_generation.media_render.box_snap import (
    keep_regions_from_n15,
    snap_replacements,
)
from app.infrastructure.workflows.campaign_generation.media_render.captions import (
    CaptionPlan,
    CaptionStyle,
    build_caption_plan,
)
from app.infrastructure.workflows.campaign_generation.media_render.common import (
    NodeUnavailable,
    download_owned_asset,
    placement_safe_zone,
    read_file_bytes,
    resolve_focus_source,
    store_private_asset,
)
from app.infrastructure.workflows.campaign_generation.media_render.compiler import (
    CompiledRender,
    CompileOptions,
    FfmpegEdlCompiler,
    decide_scene_audio,
    unsupported_scene_problems,
)
from app.infrastructure.workflows.campaign_generation.runtime import CampaignGraphDeps
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.assets.enums import AssetKind


@dataclass(frozen=True)
class RenderOutcome:
    video: dict[str, Any]
    asset_ref: dict[str, Any]
    render: CompiledRender
    caption_plan: CaptionPlan
    audio_decisions: list[dict[str, Any]]
    source_asset_id: UUID
    box_snaps: list[dict[str, Any]]


def voiceover_asset_id(state: CampaignGenerationState) -> UUID | None:
    """Approved voiceover asset from N20's audio plan (N19 fallback)."""
    outputs = state.get("node_outputs", {})
    plan = (outputs.get("N20") or {}).get("audio_plan") or {}
    raw = plan.get("voiceover_asset_id")
    if raw is None and not plan:
        n19 = outputs.get("N19") or {}
        if n19.get("status") == "succeeded":
            raw = (n19.get("audio") or {}).get("asset_id")
    return UUID(str(raw)) if raw else None


def caption_plan_for(
    state: CampaignGenerationState,
    edl: EditDecisionList,
    style: CaptionStyle | None,
) -> tuple[CaptionPlan, list[str]]:
    """Use N20's persisted plan unless a style override (N24 fix) is requested."""
    warnings: list[str] = []
    n20 = state.get("node_outputs", {}).get("N20") or {}
    if style is None and n20.get("caption_plan"):
        try:
            return CaptionPlan.model_validate(n20["caption_plan"]), warnings
        except ValueError:
            warnings.append("N20 caption plan was unreadable; layout recomputed.")
    elif style is None:
        warnings.append("N20 caption plan missing; layout computed by the compiler.")
    return (
        build_caption_plan(edl, style=style, safe_zone=placement_safe_zone(state)),
        warnings,
    )


async def render_edl(
    *,
    deps: CampaignGraphDeps,
    state: CampaignGenerationState,
    edl: EditDecisionList,
    node_id: str,
    style: CaptionStyle | None = None,
    options: CompileOptions | None = None,
    replacement_expand: dict[tuple[int, int], float] | None = None,
) -> tuple[RenderOutcome, list[str]]:
    generation_input = state.get("generation_input")
    if generation_input is None:
        raise NodeUnavailable("generation_input_missing", "No generation input.")
    problems = unsupported_scene_problems(edl)
    if problems:
        raise NodeUnavailable(
            "unsupported_edit_operation",
            "The EDL uses operations the compiler does not implement.",
            problems=problems[:50],
        )
    plan, warnings = caption_plan_for(state, edl, style)
    critical = [issue for issue in plan.issues if issue.severity == "critical"]
    if critical:
        raise NodeUnavailable(
            "caption_plan_blocked",
            "Caption/timeline plan has critical issues.",
            issues=[issue.model_dump(mode="json") for issue in critical[:50]],
        )
    source = await resolve_focus_source(deps, state, edl)
    vo_id = voiceover_asset_id(state)
    vo_path = (
        await download_owned_asset(
            deps,
            asset_id=vo_id,
            organization_id=generation_input.organization_id,
            suffix=".mp3",
        )
        if vo_id is not None
        else None
    )
    decisions = decide_scene_audio(edl, voiceover_available=vo_path is not None)
    compiler = FfmpegEdlCompiler(
        options,
        text_editor=text_editor_from_settings(),
        text_plates=text_plates_from_settings(),
        text_edit_max_seconds=settings.RUNWAY_MAX_SECONDS_PER_RENDER,
    )
    # OCR boxes/windows are imprecise: snap replacements onto the real text in
    # the footage before compiling (deterministic; never onto kept text).
    n15 = state.get("node_outputs", {}).get("N15")
    edl, snaps = await snap_replacements(
        edl,
        source.local_path,
        keep_regions_from_n15(n15 if isinstance(n15, dict) else None),
    )
    warnings = [
        *warnings,
        *(
            f"Text replacement {s.scene_index}/{s.replacement_index}: {w}"
            for s in snaps
            for w in s.warnings
        ),
    ]
    render = await compiler.compile(
        edl=edl,
        source_path=source.local_path,
        cues=plan.cues,
        audio=decisions,
        work_dir=deps.work_dir,
        voiceover_path=vo_path,
        replacement_expand=replacement_expand,
    )
    warnings = [
        *warnings,
        *(
            f"Text edit: {w}"
            for w in render.text_edit_warnings
            if not _is_budget_estimate(w)
        ),
    ]
    try:
        data = await read_file_bytes(render.output_path)
        meta = render.metadata
        asset = await store_private_asset(
            deps=deps,
            organization_id=generation_input.organization_id,
            data=data,
            mime="video/mp4",
            kind=AssetKind.VIDEO,
            origin=(
                f"Campaign workflow {node_id} render / campaign "
                f"{generation_input.campaign_id} / "
                f"{generation_input.target_country_code} / source asset {source.asset_id}"
            ),
            filename=f"campaign-{generation_input.campaign_id}-{node_id}.mp4",
            duration_ms=meta.duration_ms,
            width=meta.width,
            height=meta.height,
        )
    finally:
        shutil.rmtree(render.output_path.parent, ignore_errors=True)
    video = {
        "asset_id": str(asset.id),
        "checksum": asset.checksum,
        "mime": "video/mp4",
        "duration_ms": render.metadata.duration_ms,
        "width": render.metadata.width,
        "height": render.metadata.height,
    }
    outcome = RenderOutcome(
        video=video,
        asset_ref={
            "asset_id": str(asset.id),
            "checksum": asset.checksum,
            "mime": "video/mp4",
        },
        render=render,
        caption_plan=plan,
        audio_decisions=[d.model_dump(mode="json") for d in decisions],
        source_asset_id=source.asset_id,
        box_snaps=[s.summary() for s in snaps],
    )
    return outcome, warnings


def text_editor_from_settings() -> RunwayAlephEditor | None:
    """Aleph editor when enabled and keyed; None keeps the cover-box path."""
    if not settings.RUNWAY_TEXT_EDIT_ENABLED or settings.RUNWAY_API_KEY is None:
        return None
    return RunwayAlephEditor(
        api_key=settings.RUNWAY_API_KEY.get_secret_value(),
        base_url=settings.RUNWAY_API_BASE,
        api_version=settings.RUNWAY_API_VERSION,
        model=settings.RUNWAY_ALEPH_MODEL,
        timeout_s=float(settings.RUNWAY_TASK_TIMEOUT_S),
    )


def text_plates_from_settings() -> OpenAITextPlateMaker | None:
    """Image model that re-letters captions in the source typeface."""
    if not settings.RUNWAY_TEXT_EDIT_ENABLED or settings.OPENAI_API_KEY is None:
        return None
    return OpenAITextPlateMaker(
        api_key=settings.OPENAI_API_KEY.get_secret_value(),
        model=settings.TEXT_PLATE_MODEL,
    )


ALEPH_METHOD = "aleph_erase_plate"
_WARNING_CODE_RE = re.compile(r"\(([a-z][a-z0-9_]*)[:)]")


BUDGET_PREFIX = "aleph_budget_preflight:"


def _is_budget_estimate(warning: str) -> bool:
    """The informational preflight estimate line (not a warning)."""
    return (
        warning.startswith(BUDGET_PREFIX)
        and "skipped for the whole render" not in warning
        and "estimate failed" not in warning
    )


def _warning_code(warning: str) -> str:
    """Stable reason code for one engine warning (derived from its text)."""
    if warning.startswith(BUDGET_PREFIX):
        if "skipped for the whole render" in warning:
            return "aleph_budget_preflight"
        if "estimate failed" in warning:
            return "aleph_budget_estimate_failed"
    match = _WARNING_CODE_RE.search(warning)
    if match:
        return match.group(1)
    lowered = warning.lower()
    if "no measurable video" in lowered:
        return "no_measurable_video"
    if "window must be" in lowered:
        return "window_out_of_range"
    if "stricter prompt" in lowered:
        return "erase_retry"
    return "other"


def text_edit_summary(render: CompiledRender) -> dict[str, Any]:
    """Per-render count of how each localized text was produced.

    Records written by the Aleph engine carry method "aleph_erase_plate"; the
    compiler's own cover-box layouts carry no method, so they count as cover_box.
    """
    methods = [r.get("method") for r in render.text_replacements]
    aleph = sum(1 for m in methods if m == ALEPH_METHOD)
    warnings = [w for w in render.text_edit_warnings if not _is_budget_estimate(w)]
    estimate = next(
        (w for w in render.text_edit_warnings if _is_budget_estimate(w)), None
    )
    codes = sorted({_warning_code(w) for w in warnings})
    return {
        "replacements_total": len(methods),
        "aleph_erase_plate": aleph,
        "cover_box": len(methods) - aleph,
        "skipped_reason_codes": codes,
        "warning_count": len(warnings),
        "budget_estimate": estimate,
    }


def render_payload(outcome: RenderOutcome, *, status: str) -> dict[str, Any]:
    """Payload fields shared by N21 and a recompiling N24."""
    render = outcome.render
    plan = outcome.caption_plan
    return {
        "status": status,
        "video_asset_id": outcome.video["asset_id"],
        "video": outcome.video,
        "source_asset_id": str(outcome.source_asset_id),
        "render": {
            "compiler_version": render.compiler_version,
            "options": render.options.model_dump(mode="json"),
            "metadata": render.metadata.model_dump(mode="json"),
            "audio_video_drift_ms": render.audio_video_drift_ms,
            "scene_order": render.scene_order,
            "cues_burned": render.cues_burned,
            "passthrough": render.passthrough,
            "audio_copied": render.audio_copied,
            "reencoded_without_changes": render.reencoded_without_changes,
            "text_replacements": render.text_replacements,
            "text_edit_warnings": render.text_edit_warnings,
            "text_edit_summary": text_edit_summary(render),
            "text_edit_billed_seconds": render.text_edit_billed_seconds,
            "box_snaps": outcome.box_snaps,
        },
        "caption_style": plan.style.model_dump(mode="json"),
        "caption_layout_version": plan.layout_version,
        "audio_decisions": outcome.audio_decisions,
        "layout_warnings": [
            {
                "cue_index": cue.index,
                "scene_index": cue.scene_index,
                "code": "caption_overflow",
            }
            for cue in plan.cues
            if cue.overflow
        ],
    }
