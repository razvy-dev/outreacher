"""N23 graph node: advisory whole-video semantic review of the rendered MP4.

Alex's ``review_render_semantically()`` is frame-sample based (it strips any
issue not at a sampled frame timestamp) and uses ``critical/warning/info``
severities without a category; the roadmap contract for the composed graph needs
whole-video, time-located issues with ``critical/major/minor`` severity and a
category, so this node persists ``contracts.NormalizedRenderReview`` instead. It
keeps Alex's rule that a review with no issues is ``review_required``, never
``clear``.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.media_analysis.contracts import (
    WireRenderReview,
    normalize_render_review,
    to_resolver_issue,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.gemini_media_service import (
    SERVICE_VERSION as GEMINI_SERVICE_VERSION,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.gemini_media_service import (
    GeminiMediaAnalysisService,
    MediaAnalysisError,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.node_support import (
    find_asset_by_id,
    save_failure,
    save_success,
    save_unavailable,
    upstream_artifact_ids,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.service_factory import (
    build_media_service,
    media_model_for,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

logger = logging.getLogger(__name__)

NODE_ID = "N23"
PROMPT_ID = "campaign_generation.review_render_semantically"
PROMPT_VERSION = "1.2"
SERVICE_VERSION = f"media_analysis.review_render.2+gemini.{GEMINI_SERVICE_VERSION}"
_RENDER_NODES = ("N24", "N21")
_MAX_CONTEXT_CHARS = 24_000
_MAX_SCOPE_ITEMS = 60
_TEXT_CAP = 200
_REASON_CAP = 120
_COPY_CAP = 600


def _select_render(state: CampaignGenerationState) -> tuple[str, dict[str, Any]] | None:
    outputs = state.get("node_outputs") or {}
    for node_id in _RENDER_NODES:
        video = (outputs.get(node_id) or {}).get("video")
        if isinstance(video, dict) and video.get("asset_id"):
            return node_id, video
    return None


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _clip(value: Any, cap: int) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()[:cap]


def _int_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _n15_replacements(rules: dict[str, Any]) -> dict[tuple[int, int], dict[str, Any]]:
    """N15 replacements keyed by (output scene, order within that scene)."""
    counters: dict[int, int] = {}
    keyed: dict[tuple[int, int], dict[str, Any]] = {}
    for item in _as_list(rules.get("text_replacements")):
        if not isinstance(item, dict):
            continue
        scene = _int_or_none(item.get("output_scene_index")) or 0
        order = counters.get(scene, 0)
        counters[scene] = order + 1
        keyed[(scene, order)] = item
    return keyed


def _intended_changes(
    render: dict[str, Any], rules: dict[str, Any]
) -> list[dict[str, Any]]:
    """N21/N24 render replacements (C3), else N15's; enriched with N15 provenance."""
    from_n15 = _n15_replacements(rules)
    rendered = [
        r for r in _as_list(render.get("text_replacements")) if isinstance(r, dict)
    ]
    changes: list[dict[str, Any]] = []
    if rendered:
        for position, item in enumerate(rendered):
            scene = _int_or_none(item.get("scene_index")) or 0
            order = _int_or_none(item.get("replacement_index"))
            planned = from_n15.get(
                (scene, order if order is not None else position), {}
            )
            changes.append(
                {
                    "source_text": _clip(
                        item.get("source_text") or planned.get("source_text"), _TEXT_CAP
                    ),
                    "text": _clip(item.get("text") or planned.get("text"), _TEXT_CAP),
                    "start_ms": _int_or_none(item.get("start_ms")),
                    "end_ms": _int_or_none(item.get("end_ms")),
                    "reason": _clip(
                        item.get("reason") or planned.get("reason"), _REASON_CAP
                    ),
                }
            )
        return changes
    for item in from_n15.values():
        changes.append(
            {
                "source_text": _clip(item.get("source_text"), _TEXT_CAP),
                "text": _clip(item.get("text"), _TEXT_CAP),
                "start_ms": _int_or_none(item.get("start_ms")),
                "end_ms": _int_or_none(item.get("end_ms")),
                "reason": _clip(item.get("reason"), _REASON_CAP),
            }
        )
    return changes


def build_change_scope(
    outputs: dict[str, Any], render_node: str | None
) -> tuple[dict[str, Any], list[str]]:
    """Summarize what the render was supposed to change and keep (WP2).

    Pure and tolerant: every key is read with ``.get``; missing inputs give an
    empty scope plus the warning "change scope unavailable".
    """
    n15 = _as_dict(outputs.get("N15"))
    n14 = _as_dict(outputs.get("N14"))
    n03 = _as_dict(outputs.get("N03"))
    rules = _as_dict(n15.get("edit_rules"))
    render = _as_dict(_as_dict(outputs.get(render_node or "N21")).get("render"))
    if not render and render_node != "N21":
        render = _as_dict(_as_dict(outputs.get("N21")).get("render"))
    audio = _as_dict(rules.get("audio_plan")) or _as_dict(n14.get("audio_plan"))
    intended = _intended_changes(render, rules)
    kept = [
        {
            "source_text": _clip(d.get("source_text"), _TEXT_CAP),
            "reason": _clip(d.get("reason"), _REASON_CAP),
        }
        for d in _as_list(rules.get("on_screen_decisions"))
        if isinstance(d, dict) and d.get("action") == "keep"
    ]
    conflicts = [
        {
            "text": _clip(c.get("text") or c.get("source_text"), _TEXT_CAP),
            "reason": _clip(c.get("reason"), _REASON_CAP),
        }
        for c in _as_list(rules.get("strategy_conflicts"))
        if isinstance(c, dict)
    ]
    end_card = _as_dict(rules.get("end_card"))
    voiceover = audio.get("voiceover_required")
    if voiceover is None:
        voiceover = n14.get("voiceover_required")
    scope: dict[str, Any] = {
        "mode": rules.get("mode"),
        "no_change": rules.get("no_change") is True,
        "voiceover_expected": voiceover is True,
        "audio_reason": _clip(audio.get("reason"), _REASON_CAP),
        "intended_changes": intended,
        "kept_on_purpose": kept,
        "strategy_conflicts": conflicts,
        "speech_kinds": n03.get("speech_kinds"),
        "lyrics_present": n03.get("lyrics_present"),
        "music_present": n03.get("music_present"),
        "end_card": (
            {
                "decision": end_card.get("decision"),
                "text": _clip(end_card.get("text"), _TEXT_CAP),
            }
            if end_card
            else None
        ),
        "trimmed": [],
    }
    warnings: list[str] = []
    if not rules and not intended:
        warnings.append("Change scope unavailable; reviewed without a change plan.")
    return scope, warnings


def _localized_copy(copy: Any) -> dict[str, Any] | None:
    data = _as_dict(copy)
    if not data:
        return None
    return {
        "headline": _clip(data.get("headline"), _COPY_CAP),
        "call_to_action": _clip(data.get("call_to_action"), _COPY_CAP),
        "voiceover_text": _clip(data.get("voiceover_text"), _COPY_CAP * 3),
    }


def _json_size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, default=str))


_SCOPE_LISTS = ("intended_changes", "kept_on_purpose", "strategy_conflicts")


def fit_context(context: dict[str, Any]) -> dict[str, Any]:
    """Return a context whose JSON is always valid and under the size limit.

    Trims structurally (list caps, then per-string caps, then dropping list
    items) and records what was trimmed in ``change_scope.trimmed``; it never
    cuts a serialized string.
    """
    scope = _as_dict(context.get("change_scope"))
    trimmed = [str(t) for t in _as_list(scope.get("trimmed"))]
    for key in _SCOPE_LISTS:
        items = _as_list(scope.get(key))
        if len(items) > _MAX_SCOPE_ITEMS:
            trimmed.append(f"{key}: {len(items)} -> {_MAX_SCOPE_ITEMS}")
            scope[key] = items[:_MAX_SCOPE_ITEMS]
    scope["trimmed"] = trimmed
    context["change_scope"] = scope

    def fits() -> bool:
        return _json_size(context) <= _MAX_CONTEXT_CHARS

    cap = _MAX_SCOPE_ITEMS
    while not fits() and cap > 1:
        cap //= 2
        for key in _SCOPE_LISTS:
            items = _as_list(scope.get(key))
            if len(items) > cap:
                trimmed.append(f"{key}: {len(items)} -> {cap}")
                scope[key] = items[:cap]
    if not fits():
        for key in _SCOPE_LISTS:
            for item in _as_list(scope.get(key)):
                for field, value in list(item.items()):
                    if isinstance(value, str) and len(value) > 60:
                        item[field] = value[:60]
        trimmed.append("item text shortened to 60 characters")
    if not fits():
        for key in _SCOPE_LISTS:
            if scope.get(key):
                trimmed.append(f"{key}: {len(scope[key])} -> 0")
                scope[key] = []
    if not fits():
        context["localized_copy"] = None
        trimmed.append("localized_copy dropped")
    return context


def _passthrough(outputs: dict[str, Any], render_node: str | None) -> bool:
    render = _as_dict(_as_dict(outputs.get(render_node or "N21")).get("render"))
    return render.get("passthrough") is True


def build_review_context(
    *,
    outputs: dict[str, Any],
    render_node: str | None,
    generation_input: Any,
    duration_ms: int | None,
) -> tuple[dict[str, Any], list[str]]:
    scope, warnings = build_change_scope(outputs, render_node)
    gi = generation_input
    context: dict[str, Any] = {
        "target_country_code": gi.target_country_code if gi else None,
        "target_country_name": gi.target_country_name if gi else None,
        "target_language_code": gi.target_language_code if gi else None,
        "target_language_name": gi.target_language_name if gi else None,
        "source_language_code": gi.source_language_code if gi else None,
        "objective": _clip(gi.objective, 1000) if gi else None,
        "render_duration_ms": duration_ms,
        "change_scope": scope,
        "localized_copy": _localized_copy(outputs.get("N14")),
    }
    return fit_context(context), warnings


def build_review_render_semantically_graph_node(
    deps: CampaignGraphDeps,
    *,
    service: GeminiMediaAnalysisService | None = None,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def node(state: CampaignGenerationState) -> dict[str, Any]:
        outputs = state.get("node_outputs") or {}
        generation_input = state.get("generation_input")
        selected = _select_render(state)
        prompt = deps.prompts.load(PROMPT_ID, PROMPT_VERSION)
        model = service.model if service else media_model_for(deps)
        render_node, video = selected if selected else (None, {})
        duration_ms = video.get("duration_ms")
        context, scope_warnings = build_review_context(
            outputs=outputs,
            render_node=render_node,
            generation_input=generation_input,
            duration_ms=duration_ms,
        )
        n14 = _as_dict(outputs.get("N14"))
        n03 = _as_dict(outputs.get("N03"))
        input_hash = canonical_hash(
            {
                "node": NODE_ID,
                "service_version": SERVICE_VERSION,
                "model": model,
                "prompt_hash": prompt.content_hash,
                "render_node": render_node,
                "render_asset_id": video.get("asset_id"),
                "render_checksum": video.get("checksum"),
                "context_hash": canonical_hash(context),
                "n03_hash": canonical_hash(n03) if n03 else None,
                "n14_hash": canonical_hash(n14) if n14 else None,
                "target_country": (
                    generation_input.target_country_code if generation_input else None
                ),
                "target_language": (
                    generation_input.target_language_code if generation_input else None
                ),
            }
        )
        attempt = deps.persistence.begin_attempt(
            run=deps.run,
            node_id=NODE_ID,
            input_hash=input_hash,
            input_artifact_ids=upstream_artifact_ids(
                state, *_RENDER_NODES, "N03", "N14", "N15"
            ),
            service_version=SERVICE_VERSION,
        )
        if selected is None:
            return save_unavailable(deps, attempt, NODE_ID, "no_render")
        render_ref = {
            "render_node": render_node,
            "render_asset_id": str(video.get("asset_id")),
            "render_checksum": video.get("checksum"),
        }
        scope = context["change_scope"]
        if scope.get("no_change") or _passthrough(outputs, render_node):
            return save_unavailable(
                deps, attempt, NODE_ID, "no_change_render", **render_ref
            )
        analyzer = service or build_media_service(deps)
        if analyzer is None:
            return save_unavailable(
                deps, attempt, NODE_ID, "provider_unavailable", **render_ref
            )
        try:
            asset = find_asset_by_id(deps, video.get("asset_id"))
            if asset is None:
                return save_failure(
                    deps,
                    attempt,
                    NODE_ID,
                    code="render_asset_not_found",
                    message="Render asset not found for this organization.",
                    **render_ref,
                )
            deps.work_dir.mkdir(parents=True, exist_ok=True)
            path = deps.work_dir / f"render-{asset.id}.mp4"
            if not path.exists() or path.stat().st_size == 0:
                data = await deps.storage.download_bytes(key=asset.storage_key)
                tmp = path.with_suffix(".part")
                tmp.write_bytes(data)
                tmp.replace(path)
            if duration_ms is None and asset.duration:
                duration_ms = asset.duration
                context["render_duration_ms"] = duration_ms
            result = await analyzer.analyze_video(
                video_path=path,
                instructions=prompt.content,
                context="Context JSON:\n" + json.dumps(context, ensure_ascii=False),
                response_model=WireRenderReview,
            )
            review = normalize_render_review(result.output, duration_ms=duration_ms)
            warnings = [*review.warnings, *scope_warnings]
            if not n14:
                warnings.append(
                    "Localized copy (N14) unavailable; reviewed without it."
                )
            if scope["trimmed"]:
                warnings.append(
                    "Review context was trimmed: " + "; ".join(scope["trimmed"][:5])
                )
            rich = review.model_dump(mode="json")
            rich_issues = rich.pop("issues")
            payload: dict[str, Any] = {
                **rich,
                # Full-fidelity list (original severity, float confidence, end_ms,
                # category) and the C4 list N24 validates as SemanticReviewIssue.
                "review_issues": rich_issues,
                "issues": [to_resolver_issue(i) for i in review.issues],
                "change_scope": scope,
                **render_ref,
                "warnings": warnings,
                "issue_counts": {
                    sev: sum(1 for i in review.issues if i.severity == sev)
                    for sev in ("critical", "major", "minor")
                },
                "provider": result.provider,
                "model_version": result.model_version,
                "prompt_id": prompt.prompt_id,
                "prompt_version": prompt.version,
            }
            return save_success(
                deps,
                attempt,
                NODE_ID,
                payload,
                warnings=warnings,
                provider=result.provider,
                model_version=result.model_version,
                prompt_id=f"{prompt.prompt_id}@v{prompt.version}",
                prompt_hash=prompt.content_hash,
                usage=result.usage.as_dict(),
            )
        except (MediaAnalysisError, AppError) as exc:
            logger.warning("n23_semantic_review_failed code=%s", exc.code)
            return save_failure(
                deps,
                attempt,
                NODE_ID,
                code=exc.code,
                message="Semantic render review failed.",
                **render_ref,
            )
        except Exception:
            logger.exception("n23_semantic_review_error")
            return save_failure(
                deps,
                attempt,
                NODE_ID,
                code="semantic_review_error",
                message="Semantic render review failed unexpectedly.",
                **render_ref,
            )

    return node
