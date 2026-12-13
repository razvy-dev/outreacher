"""N24 graph node: bounded deterministic fixes with at most one recompile."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from app.core.config import settings
from app.infrastructure.workflows.campaign_generation.media_render.captions import (
    CaptionStyle,
)
from app.infrastructure.workflows.campaign_generation.media_render.common import (
    GraphNode,
    NodeResult,
    NodeUnavailable,
    read_edit_decision_list,
    run_media_node,
)
from app.infrastructure.workflows.campaign_generation.media_render.compiler import (
    COMPILER_VERSION,
)
from app.infrastructure.workflows.campaign_generation.media_render.render_service import (
    render_edl,
    render_payload,
)
from app.infrastructure.workflows.campaign_generation.nodes.resolve_render_issues import (
    SAFE_FIX_CODES,
    RenderIssueFix,
)
from app.infrastructure.workflows.campaign_generation.nodes.review_render_semantically import (
    SemanticReviewIssue,
)
from app.infrastructure.workflows.campaign_generation.runtime import CampaignGraphDeps
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

NODE_ID = "N24"
MAX_RECOMPILES = 1
LAYOUT_FIX_CODES = frozenset(
    {
        "caption_overflow",
        "text_overflow",
        "known_overlay_safe_zone_violation",
        "subtitle_interval_out_of_bounds",
        "caption_timing_overlap",
    }
)
# N23 codes meaning burned-in source text shows through / collides with an
# in-place replacement. The fix only grows that replacement's opaque box; the
# localized copy itself is never changed or invented here.
# Contract C4: N23 reports a defective in-place cover as these codes.
REPLACEMENT_FIX_CODES = frozenset({"source_text_visible", "source_language_leakage"})
_N23_CATEGORY_CODES = {"replacement_defect": "source_text_visible"}
_N23_SEVERITY = {
    "critical": "warning",  # N23 is advisory: never critical for N24 (C4)
    "major": "warning",
    "warning": "warning",
    "minor": "info",
    "info": "info",
}
_ISSUE_KEYS = (
    "code",
    "severity",
    "description",
    "confidence",
    "frame_timestamp_ms",
    "scene_index",
    "evidence",
    "recommended_action",
)
REPLACEMENT_EXPAND_FACTOR = 1.15
REPLACEMENT_MATCH_SLACK_MS = 250
FIXABLE_CODES = SAFE_FIX_CODES | LAYOUT_FIX_CODES
# N22 reports free-text critical issues; only these map to deterministic fixes.
_N22_FIXABLE_PREFIXES = {
    "Audio/video endpoint drift exceeds": "deterministic_audio_trim",
    "Audio/video endpoint timing could not be measured": "deterministic_audio_trim",
}


def _finding(code: str, severity: str, message: str, source: str) -> dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "message": message[:1000],
        "source": source,
    }


def _replacements_at(
    state: CampaignGenerationState, timestamp_ms: int | None
) -> list[tuple[int, int]]:
    """(scene, replacement) keys of rendered replacements visible near a time."""
    n21 = state.get("node_outputs", {}).get("N21") or {}
    keys: list[tuple[int, int]] = []
    for item in (n21.get("render") or {}).get("text_replacements") or []:
        start, end = int(item.get("start_ms", 0)), int(item.get("end_ms", 0))
        if timestamp_ms is None or (
            start - REPLACEMENT_MATCH_SLACK_MS
            <= timestamp_ms
            < end + REPLACEMENT_MATCH_SLACK_MS
        ):
            keys.append((int(item["scene_index"]), int(item["replacement_index"])))
    return keys


def normalize_n23_issue(raw: object) -> SemanticReviewIssue | None:
    """Coerce an N23 issue (C4 shape or the richer review shape) for N24."""
    if not isinstance(raw, dict):
        return None
    try:
        issue = SemanticReviewIssue.model_validate(raw)
    except ValidationError:
        pass
    else:
        # N23 is advisory (C4): never critical for N24.
        if issue.severity == "critical":
            issue = issue.model_copy(update={"severity": "warning"})
        return issue
    code = raw.get("code") or raw.get("category")
    code = _N23_CATEGORY_CODES.get(str(code), code)
    description = raw.get("description") or raw.get("message") or raw.get("title")
    confidence = raw.get("confidence")
    if isinstance(confidence, int | float) and not isinstance(confidence, bool):
        confidence = (
            "high" if confidence >= 0.8 else "medium" if confidence >= 0.5 else "low"
        )
    timestamp = raw.get("frame_timestamp_ms", raw.get("time_ms"))
    candidate = {
        key: raw.get(key) for key in _ISSUE_KEYS if raw.get(key) is not None
    } | {
        "code": str(code or "")[:64],
        "severity": _N23_SEVERITY.get(str(raw.get("severity")), "warning"),
        "description": str(description or "")[:3000],
        "confidence": confidence
        if confidence in {"high", "medium", "low", "unknown"}
        else "unknown",
        "frame_timestamp_ms": int(timestamp)
        if isinstance(timestamp, int | float) and timestamp >= 0
        else None,
    }
    if not isinstance(candidate.get("scene_index"), int):
        candidate.pop("scene_index", None)
    try:
        return SemanticReviewIssue.model_validate(candidate)
    except ValidationError:
        return None


def collect_findings(
    state: CampaignGenerationState,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Split N21/N22/N23 findings into (fixable, unresolved, warnings)."""
    outputs = state.get("node_outputs", {})
    fixable: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    warnings: list[str] = []

    n22 = outputs.get("N22") or {}
    if not n22 or n22.get("status") == "unavailable":
        warnings.append(
            "Technical QA (N22) is unavailable; no technical findings used."
        )
    for issue in n22.get("critical_issues") or []:
        text = str(issue)
        code = next(
            (
                c
                for prefix, c in _N22_FIXABLE_PREFIXES.items()
                if text.startswith(prefix)
            ),
            None,
        )
        if code is not None:
            fixable.append(_finding(code, "critical", text, "N22"))
        else:
            unresolved.append(
                _finding("technical_qa_critical", "critical", text, "N22")
            )

    n23 = outputs.get("N23") or {}
    if not n23 or n23.get("status") == "unavailable":
        warnings.append(
            "Semantic review (N23) is unavailable; treated as no located issues."
        )
    for raw in n23.get("issues") or []:
        issue = normalize_n23_issue(raw)
        if issue is None:
            warnings.append("An N23 issue did not match the review schema; ignored.")
            continue
        finding = _finding(issue.code, issue.severity, issue.description, "N23")
        if issue.code in REPLACEMENT_FIX_CODES:
            keys = _replacements_at(state, issue.frame_timestamp_ms)
            if keys:
                fixable.append(
                    {**finding, "code": "replacement_box_expand", "targets": keys}
                )
                continue
        if issue.code in FIXABLE_CODES:
            fixable.append(finding)
        elif issue.severity == "critical":
            unresolved.append(finding)
        else:
            warnings.append(f"Advisory N23 issue kept for human review: {issue.code}.")

    for item in (outputs.get("N21") or {}).get("layout_warnings") or []:
        fixable.append(
            _finding(
                "caption_overflow",
                "warning",
                f"Cue {item.get('cue_index')} overflowed its text box in the render.",
                "N21",
            )
        )
    return fixable, unresolved, warnings


def _prior_recompiles(state: CampaignGenerationState) -> int:
    prior = state.get("node_outputs", {}).get(NODE_ID) or {}
    return int((prior.get("attempts") or {}).get("recompile_count", 0))


def build_resolve_render_issues_graph_node(deps: CampaignGraphDeps) -> GraphNode:
    async def resolve_render_issues_node(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        async def body() -> NodeResult:
            outputs = state.get("node_outputs", {})
            n21 = outputs.get("N21") or {}
            if n21.get("status") != "rendered" or not n21.get("video_asset_id"):
                raise NodeUnavailable(
                    "no_render_to_resolve", "N21 produced no rendered video."
                )
            fixable, unresolved, warnings = collect_findings(state)
            recompiles = _prior_recompiles(state)
            attempts = {"recompile_count": recompiles, "max_recompiles": MAX_RECOMPILES}
            critical_unresolved = [f for f in unresolved if f["severity"] == "critical"]

            if not fixable and not critical_unresolved:
                return NodeResult(
                    payload={
                        "status": "no_changes",
                        "video_asset_id": n21["video_asset_id"],
                        "video": n21["video"],
                        "fixes": [],
                        "unresolved": unresolved,
                        "attempts": attempts,
                        "warnings": warnings,
                    },
                    assets=[
                        {
                            "asset_id": n21["video"]["asset_id"],
                            "checksum": n21["video"]["checksum"],
                            "mime": n21["video"]["mime"],
                        }
                    ],
                    warnings=warnings,
                )

            if not fixable or recompiles >= MAX_RECOMPILES:
                if fixable:
                    warnings.append(
                        "Recompile limit reached; fixable issues remain unresolved."
                    )
                    unresolved = unresolved + fixable
                return NodeResult(
                    payload={
                        "status": "blocked",
                        "unresolved": unresolved,
                        "fixes": [],
                        "attempts": attempts,
                        "superseded_video_asset_id": n21["video_asset_id"],
                        "warnings": warnings,
                    },
                    warnings=warnings,
                )

            edl = read_edit_decision_list(state)
            layout_fix = any(f["code"] in LAYOUT_FIX_CODES for f in fixable)
            previous_style = CaptionStyle.model_validate(n21.get("caption_style") or {})
            style = (
                CaptionStyle(
                    font_scale=round(previous_style.font_scale * 0.85, 3),
                    safe_zone_inset=min(0.1, previous_style.safe_zone_inset + 0.02),
                    max_reading_speed_cps=previous_style.max_reading_speed_cps,
                )
                if layout_fix
                else previous_style
            )
            replacement_expand = {
                tuple(key): REPLACEMENT_EXPAND_FACTOR
                for f in fixable
                if f["code"] == "replacement_box_expand"
                for key in f.get("targets", [])
            }
            outcome, render_warnings = await render_edl(
                deps=deps,
                state=state,
                edl=edl,
                node_id=NODE_ID,
                style=style,
                replacement_expand=replacement_expand or None,
            )
            warnings += render_warnings
            still_overflowing = any(cue.overflow for cue in outcome.caption_plan.cues)
            drift = outcome.render.audio_video_drift_ms
            drift_ok = (
                drift is not None and drift <= settings.CAMPAIGN_AV_DRIFT_TOLERANCE_MS
            )

            def verified(code: str) -> bool:
                if code == "caption_overflow":
                    return not still_overflowing
                if code == "deterministic_audio_trim":
                    return drift_ok
                return True

            fixes = []
            for f in fixable:
                ok = verified(f["code"])
                fixes.append(
                    RenderIssueFix(
                        issue_code=f["code"],
                        disposition="fixed_deterministically" if ok else "unresolved",
                        rationale=(
                            "Recompiled with smaller captions inside a tighter safe zone."
                            if f["code"] in LAYOUT_FIX_CODES
                            else (
                                "Recompiled with the affected text-replacement cover "
                                f"box grown {REPLACEMENT_EXPAND_FACTOR}x; copy unchanged."
                            )
                            if f["code"] == "replacement_box_expand"
                            else f"Recompiled with exact audio pad/trim; drift {drift} ms."
                        ),
                    ).model_dump(mode="json")
                )
                if not ok:
                    unresolved.append({**f, "severity": "critical"})
                    critical_unresolved.append(f)
            attempts["recompile_count"] = recompiles + 1
            payload = render_payload(outcome, status="rerendered")
            if critical_unresolved:
                # A defective render must not be bound by the final gate.
                payload.pop("video_asset_id")
                payload["status"] = "blocked"
            payload.update(
                {
                    "fixes": fixes,
                    "unresolved": unresolved,
                    "attempts": attempts,
                    "superseded_video_asset_id": n21["video_asset_id"],
                    "warnings": warnings,
                }
            )
            return NodeResult(
                payload=payload,
                assets=[outcome.asset_ref],
                warnings=warnings,
                provider="ffmpeg",
                model_version=COMPILER_VERSION,
            )

        return await run_media_node(
            deps=deps,
            state=state,
            node_id=NODE_ID,
            input_node_ids=("N15", "N20", "N21", "N22", "N23"),
            body=body,
        )

    return resolve_render_issues_node
