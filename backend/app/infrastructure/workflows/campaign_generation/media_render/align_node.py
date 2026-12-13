"""N20 graph node: caption cues + explicit audio plan on the EDL output timeline."""

from __future__ import annotations

from typing import Any

from app.infrastructure.workflows.campaign_generation.media_render.captions import (
    CANVAS_HEIGHT,
    CANVAS_WIDTH,
    FONT_FILE,
    build_caption_plan,
)
from app.infrastructure.workflows.campaign_generation.media_render.common import (
    GraphNode,
    NodeResult,
    placement_safe_zone,
    read_edit_decision_list,
    run_media_node,
)
from app.infrastructure.workflows.campaign_generation.media_render.compiler import (
    DUCKING_DESCRIPTION,
    VOICEOVER_MAX_TEMPO,
    decide_scene_audio,
    fit_voiceover,
)
from app.infrastructure.workflows.campaign_generation.media_render.font_metrics import (
    load_font_metrics,
)
from app.infrastructure.workflows.campaign_generation.media_render.replacements import (
    check_replacements,
)
from app.infrastructure.workflows.campaign_generation.nodes.align_audio_and_captions import (
    AudioAlignmentIssue,
)
from app.infrastructure.workflows.campaign_generation.runtime import CampaignGraphDeps
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

NODE_ID = "N20"


def build_align_audio_and_captions_graph_node(deps: CampaignGraphDeps) -> GraphNode:
    async def align_audio_and_captions_node(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        async def body() -> NodeResult:
            edl = read_edit_decision_list(state)
            n19 = state.get("node_outputs", {}).get("N19") or {}
            voiceover = n19.get("audio") if n19.get("status") == "succeeded" else None
            plan = build_caption_plan(edl, safe_zone=placement_safe_zone(state))
            extra_issues: list[AudioAlignmentIssue] = []
            # Minimal-change plans ("keep" everywhere) never request narration:
            # no voiceover fitting, no voiceover warnings, source audio untouched.
            # N14 ``voiceover_required=False`` means no narration was planned.
            # N19 absent (routed around) or "skipped" also means no narration
            # (contract C7); only "unavailable" means a needed VO failed.
            # ``mute`` is not a narration request (X12).
            n14 = state.get("node_outputs", {}).get("N14") or {}
            n19_raw = state.get("node_outputs", {}).get("N19")
            n19_skipped = not n19_raw or n19_raw.get("status") == "skipped"
            voiceover_requested = (
                n14.get("voiceover_required") is not False
                and not n19_skipped
                and any(
                    s.audio_action in {"replace_voiceover", "mix_approved"}
                    for s in edl.scenes
                )
            )
            if not voiceover_requested:
                voiceover = None
                n19 = {**n19, "reason": n19.get("reason") or "not_requested"}
            replacement_findings, replacement_layouts = check_replacements(
                edl, load_font_metrics(FONT_FILE), CANVAS_WIDTH, CANVAS_HEIGHT
            )
            extra_issues.extend(
                AudioAlignmentIssue(code=code, severity=severity, message=message)
                for code, severity, message in replacement_findings
            )
            fit = None
            vo_ms = n19.get("voiceover_duration_ms")
            if voiceover is not None:
                if isinstance(vo_ms, int) and vo_ms > 0:
                    fit = fit_voiceover(vo_ms, plan.output_duration_ms)
                    if not fit.fits:
                        extra_issues.append(
                            AudioAlignmentIssue(
                                code="voiceover_too_long",
                                severity="critical",
                                message=(
                                    f"Localized voiceover is {vo_ms} ms but the video is "
                                    f"{plan.output_duration_ms} ms; even "
                                    f"{VOICEOVER_MAX_TEMPO}x speed-up would cut it. "
                                    "This is an unresolved localization/timing failure; "
                                    "shorten the script or revise the edit instead of "
                                    "falling back to source-language audio."
                                ),
                            )
                        )
                        voiceover = None
                        n19 = {**n19, "reason": "voiceover_too_long"}
                else:
                    extra_issues.append(
                        AudioAlignmentIssue(
                            code="voiceover_duration_unresolved",
                            severity="critical",
                            message=(
                                "Localized voiceover duration could not be measured, "
                                "so fit cannot be verified. This is an unresolved "
                                "localization/timing failure; re-render or shorten "
                                "the script instead of falling back to source audio."
                            ),
                        )
                    )
                    voiceover = None
                    n19 = {**n19, "reason": "voiceover_duration_unresolved"}
            decisions = decide_scene_audio(
                edl, voiceover_available=voiceover is not None
            )
            warnings = list(plan.warnings)
            warnings.extend(i.message for i in extra_issues)
            fallback = [
                d.scene_index
                for d in decisions
                if d.requested in {"replace_voiceover", "mix_approved"}
                and d.effective == "keep"
            ]
            if voiceover is None:
                mode = "keep_source_audio"
                text_note = (
                    "localized text is replaced in place over the source text"
                    if replacement_layouts
                    else "localized text is delivered as burned-in captions"
                    if plan.cues
                    else "the video is otherwise unchanged"
                )
                label = (
                    "No voiceover requested; source audio is kept untouched and "
                    f"{text_note}."
                    if not voiceover_requested
                    else "Voiceover unavailable "
                    f"({n19.get('reason', 'not_run')}); source audio is kept and "
                    f"{text_note}."
                )
                if fallback and voiceover_requested:
                    warnings.append(
                        "Scenes requested a voiceover that is unavailable; "
                        f"source audio kept for scenes {fallback}."
                    )
            else:
                voiceover_only = all(
                    d.effective in {"voiceover", "mute"} for d in decisions
                ) and any(d.effective == "voiceover" for d in decisions)
                mode = "replace_voiceover" if voiceover_only else "mix_approved"
                provider = n19.get("provider", "unknown")
                voice = n19.get("voice_id", "unknown")
                tempo_note = (
                    f"; sped up {fit.tempo}x to fit"
                    if fit is not None and fit.tempo > 1.0
                    else "; padded with silence to the video length"
                )
                label = (
                    (
                        "AI-generated voiceover only (source audio removed)"
                        if voiceover_only
                        else "AI-generated voiceover over ducked source audio "
                        f"(mix_approved: {DUCKING_DESCRIPTION})"
                    )
                    + f" - {provider} voice {voice}{tempo_note}. Captions follow "
                    "EDL scene timing; the narration is not word-aligned."
                )
                warnings.append(
                    "Voiceover is not word-aligned; captions use scene intervals."
                )
            all_issues = [*plan.issues, *extra_issues]
            critical = [i for i in all_issues if i.severity == "critical"]
            status = (
                "blocked"
                if critical
                else "ready_voiceover_captions"
                if voiceover is not None
                else "ready_source_audio_captions"
            )
            payload = {
                "status": status,
                "audio_plan": {
                    "mode": mode,
                    "label": label,
                    "voiceover_asset_id": voiceover.get("asset_id")
                    if voiceover
                    else None,
                    "voiceover_unavailable_reason": None
                    if voiceover
                    else n19.get("reason", "not_run"),
                    "fallback_scene_indices": fallback,
                    "voiceover_duration_ms": fit.voiceover_ms if fit else None,
                    "voiceover_tempo": fit.tempo if fit else None,
                    "voiceover_provider": n19.get("provider") if voiceover else None,
                    "voiceover_voice_id": n19.get("voice_id") if voiceover else None,
                    "ai_generated_voice": voiceover is not None,
                    "ai_voice_disclosure": n19.get("ai_voice_disclosure")
                    if voiceover
                    else None,
                    "ducking": DUCKING_DESCRIPTION if mode == "mix_approved" else None,
                    "scene_audio_actions": [
                        d.model_dump(mode="json") for d in decisions
                    ],
                },
                "captions": [
                    {
                        "start_ms": cue.start_ms,
                        "end_ms": cue.end_ms,
                        "text": cue.text,
                        "box": cue.box.model_dump(mode="json"),
                        "kind": cue.kind,
                        "scene_index": cue.scene_index,
                        "reading_speed_cps": cue.reading_speed_cps,
                    }
                    for cue in plan.cues
                ],
                "caption_plan": plan.model_dump(mode="json"),
                "text_replacements": replacement_layouts,
                "output_duration_ms": plan.output_duration_ms,
                "issues": [i.model_dump(mode="json") for i in all_issues],
                "warnings": warnings,
            }
            return NodeResult(payload=payload, warnings=warnings)

        return await run_media_node(
            deps=deps,
            state=state,
            node_id=NODE_ID,
            input_node_ids=("N15", "N19", "N11"),
            body=body,
        )

    return align_audio_and_captions_node
