"""Pure topology of the composed campaign graph (no node factories imported).

``compose_campaign_graph`` wires any mapping of node id -> async node callable,
so the routing can be compiled and drawn with stub nodes (operator scripts,
contract checks) while ``graph.build_campaign_generation_graph`` supplies the
real factories. One invocation covers one (country, source Short) run.

Parallel groups (LangGraph supersteps, explicit joins):

- A: after N01, [N02 -> N03 -> N04] runs beside N05 (N05 reads only the run
  snapshot/generation input). ``J01`` is a deferred join, so it fires once
  after both branches settle -- also on the text-only route where N02-N04 are
  skipped -- and routes to N06 or END.
- B: after N07, N08/N09/N10/N11 fan out and join (list edge) at ``J02``,
  which routes to N12 or END when any branch failed (a missing branch never
  counts as success).

Everything else is sequential: N12 -> N14 -> N15 (consumes N14 captions) ->
N16 -> N17 -> N18 once -> (N16 -> N17) -> render -> N26 -> END. N13/N25
remain available only to resume runs paused by older graph versions. The render
segment has three shapes, chosen from ``node_outputs`` by ``render_gates``
(minimal-change localization, default is KEEP):

- full (a voiceover is needed: direct-address speech, no singing, script and
  audio plan agree): N19 -> N20 -> N21 -> N22 -> N23 -> N24 -> at most one
  rerender re-check (N22 -> N23) -> N26.
- no voice (text replacement only, or nothing to say): N19 is routed around,
  N17/N18 go straight to N20 -> N21 -> N22 -> N23 -> N24 -> N26.
- no change (``edit_rules.no_change`` and no voice): passthrough re-mux,
  N20 -> N21 -> N22 -> N26. N23/N24 are skipped (nothing to review or fix), so
  the "second failed technical check ends the run" rule cannot apply.

``render_gates.voice_mode`` is the single seam for a future dubbing node.

Text-only runs (no source Short) skip N02-N04 and N15/N16/N19-N26:
N14 -> N17 -> N18 once -> N17 -> END. Export needs a rendered video artifact,
so a text-only run finishes after copy QA (an insufficient-evidence strategy
runs in conservative mode).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, cast
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.render_gates import (
    is_no_change,
    voice_mode,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

logger = logging.getLogger(__name__)

NodeFn = Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]

RECURSION_LIMIT = 80

NODE_NAMES: dict[str, str] = {
    "N01": "N01_validate_and_snapshot",
    "N02": "N02_inspect_source_media",
    "N03": "N03_transcribe_and_ocr",
    "N04": "N04_analyze_source_strategy",
    "N05": "N05_retrieve_org_knowledge",
    "N06": "N06_plan_research",
    "N07": "N07_research_market_evidence",
    "N08": "N08_map_audience_and_interests",
    "N09": "N09_assess_competitors_and_conventions",
    "N10": "N10_assess_consumer_and_offer_fit",
    "N11": "N11_verify_placement_constraints",
    "N12": "N12_synthesize_strategy",
    "N13": "N13_await_strategy_approval",
    "N14": "N14_draft_localized_copy",
    "N15": "N15_plan_video_edit",
    "N16": "N16_preflight_render",
    "N17": "N17_evaluate_draft",
    "N18": "N18_revise_draft_once",
    "N19": "N19_generate_voiceover",
    "N20": "N20_align_audio_and_captions",
    "N21": "N21_compile_video",
    "N22": "N22_validate_render_technically",
    "N23": "N23_review_render_semantically",
    "N24": "N24_resolve_render_issues",
    "N25": "N25_await_final_review",
    "N26": "N26_package_and_export",
}
JOIN_SOURCE = "J01_join_source_and_knowledge"
JOIN_RESEARCH = "J02_join_research_branches"
SOURCE_BRANCH = ("N02", "N03", "N04", "N05")
RESEARCH_BRANCH = ("N08", "N09", "N10", "N11")
AWAITING_STAGES = frozenset({"awaiting_strategy_approval", "awaiting_final_review"})


def _n(node_id: str) -> str:
    return NODE_NAMES[node_id]


def _render_entry(state: CampaignGenerationState) -> str:
    """N19 only when a TTS voiceover is needed, else straight to N20."""
    return _n("N19") if voice_mode(state) == "tts_mix" else _n("N20")


def has_video(state: CampaignGenerationState) -> bool:
    """True when the run adapts a source Short (mirrors ``runtime.focus_short``)."""
    generation_input = state.get("generation_input")
    return bool(generation_input is not None and generation_input.shorts)


def _error(state: CampaignGenerationState, node_id: str) -> bool:
    return bool((state.get("stage_errors") or {}).get(node_id))


def _output(state: CampaignGenerationState, node_id: str) -> dict[str, Any]:
    value = (state.get("node_outputs") or {}).get(node_id)
    return value if isinstance(value, dict) else {}


def _status(state: CampaignGenerationState, node_id: str) -> str | None:
    payload = _output(state, node_id)
    value = payload.get("overall_status", payload.get("status"))
    return value if isinstance(value, str) else None


def guard_node(
    node_id: str, node: NodeFn, on_error: Callable[[], None] | None = None
) -> NodeFn:
    """Turn an unexpected node exception into a routed ``stage_errors`` entry.

    Nodes persist their own failed attempts; the guard keeps the full traceback
    in the worker log and stops the route cleanly instead of crashing the
    superstep (which would also cancel sibling parallel branches mid-write).
    """

    async def guarded(state: CampaignGenerationState) -> dict[str, Any]:
        try:
            return await node(state)
        except Exception as exc:
            code = exc.code if isinstance(exc, AppError) else "NODE_EXCEPTION"
            if on_error is not None:
                try:
                    on_error()  # e.g. roll back the shared DB session
                except Exception:
                    logger.warning("Campaign node %s error hook failed", node_id)
            logger.error(
                "Campaign node %s failed run=%s code=%s",
                node_id,
                state.get("workflow_run_id"),
                code,
                exc_info=True,
            )
            return {"current_stage": node_id, "stage_errors": {node_id: code[:64]}}

    guarded.__name__ = f"guarded_{node_id}"
    return guarded


def _count_revision(node: NodeFn) -> NodeFn:
    """Count the single N18 pass and promote a revision into N14/N15 state.

    N18 persists the revised copy/EDL as new N14/N15 artifact versions and
    returns them inside its payload. Promoting them to ``node_outputs`` /
    ``workflow_artifact_ids`` under N14/N15 keeps every downstream reader
    (N16, N19-N21, N24) on the revised version and matches what resume
    hydration (newest artifact per node) rebuilds.
    """

    async def counted(state: CampaignGenerationState) -> dict[str, Any]:
        update = await node(state)
        payload = (update.get("node_outputs") or {}).get("N18") or {}
        if isinstance(payload, dict) and payload.get("status") == "revised":
            outputs = dict(update.get("node_outputs") or {})
            artifact_ids = dict(update.get("workflow_artifact_ids") or {})
            for node_id, key in (("N14", "copy"), ("N15", "edit")):
                revised = payload.get(f"revised_{key}")
                raw_id = payload.get(f"revised_{key}_artifact_id")
                if isinstance(revised, dict) and revised and raw_id:
                    try:
                        artifact_ids[node_id] = UUID(str(raw_id))
                    except ValueError:
                        continue
                    outputs[node_id] = revised
            update = {
                **update,
                "node_outputs": outputs,
                "workflow_artifact_ids": artifact_ids,
            }
        # Record N18 as the stage so a run that ends here reports N18_<status>
        # (N16 was the last node that set current_stage, which was misleading).
        return {"current_stage": "N18", **update, "revision_count": 1}

    return counted


def _count_rerender(node: NodeFn) -> NodeFn:
    async def counted(state: CampaignGenerationState) -> dict[str, Any]:
        update = await node(state)
        payload = (update.get("node_outputs") or {}).get("N24") or {}
        if isinstance(payload, dict) and payload.get("status") == "rerendered":
            return {**update, "rerender_count": 1}
        return update

    return counted


async def _join(_state: CampaignGenerationState) -> dict[str, Any]:
    return {}


# --------------------------------------------------------------------- routers
def route_entry(state: CampaignGenerationState) -> str:
    resume_from = state.get("resume_from")
    if resume_from == "N13":
        return _n("N13")
    if resume_from == "N25":
        return _n("N25")
    return _n("N01")


def route_after_n01(state: CampaignGenerationState) -> list[str] | str:
    if _error(state, "N01"):
        return END
    if has_video(state):
        return [_n("N02"), _n("N05")]
    return [_n("N05")]


def _next_or_end(node_id: str, next_node: str) -> Callable[..., str]:
    def route(state: CampaignGenerationState) -> str:
        return END if _error(state, node_id) else next_node

    route.__name__ = f"route_after_{node_id.lower()}"
    return route


def route_after_join_source(state: CampaignGenerationState) -> str:
    return END if any(_error(state, n) for n in SOURCE_BRANCH) else _n("N06")


def route_after_n07(state: CampaignGenerationState) -> list[str] | str:
    if _error(state, "N07"):
        return END
    return [_n(node_id) for node_id in RESEARCH_BRANCH]


def route_after_join_research(state: CampaignGenerationState) -> str:
    return END if any(_error(state, n) for n in RESEARCH_BRANCH) else _n("N12")


def _route_gate(node_id: str, next_node: str) -> Callable[..., str]:
    def route(state: CampaignGenerationState) -> str:
        if _error(state, node_id) or state.get("current_stage") in AWAITING_STAGES:
            return END
        return next_node

    route.__name__ = f"route_after_{node_id.lower()}"
    return route


def route_after_n14(state: CampaignGenerationState) -> str:
    if _error(state, "N14"):
        return END
    return _n("N15") if has_video(state) else _n("N17")


def route_after_n16(state: CampaignGenerationState) -> str:
    if _error(state, "N16"):
        return END
    if _status(state, "N16") == "blocked" and state.get("revision_count", 0) >= 1:
        return END  # still blocked after the single revision
    return _n("N17")


def route_after_n17(state: CampaignGenerationState) -> str:
    if _error(state, "N17"):
        return END
    if state.get("revision_count", 0) < 1:
        return _n("N18")  # N18 decides not_needed vs revised (at most once)
    if _status(state, "N17") == "blocked":
        return END  # unresolved critical defects block rendering
    return _render_entry(state) if has_video(state) else END


def route_after_n18(state: CampaignGenerationState) -> str:
    status = _status(state, "N18")
    # A strategy/offer change exceeds the single bounded revision. Stop this
    # run and surface the proposed change; do not silently alter approved facts.
    if _error(state, "N18") or status in {"blocked", "strategy_change_required"}:
        return END
    if status == "revised":
        return _n("N16") if has_video(state) else _n("N17")
    # not_needed / revision_limit_reached / unavailable: nothing changed, so no
    # re-check -- but never render a plan that preflight blocked.
    if not has_video(state):
        return END
    return END if _status(state, "N16") == "blocked" else _render_entry(state)


def route_after_n22(state: CampaignGenerationState) -> str:
    if _error(state, "N22"):
        return END
    if state.get("rerender_count", 0) >= 1 and _status(state, "N22") == "failed":
        return END  # the single rerender did not pass technical QA
    return _n("N26") if is_no_change(state) else _n("N23")


def route_after_n23(state: CampaignGenerationState) -> str:
    if _error(state, "N23"):
        return END
    return _n("N26") if state.get("rerender_count", 0) >= 1 else _n("N24")


def route_after_n24(state: CampaignGenerationState) -> str:
    if _error(state, "N24") or _status(state, "N24") == "blocked":
        return END
    if _status(state, "N24") == "rerendered":
        return _n("N22")  # bounded: N24 never runs again after a rerender
    return _n("N26")


def compose_campaign_graph(
    nodes: Mapping[str, NodeFn], *, on_error: Callable[[], None] | None = None
) -> Any:
    """Compile the N01-N26 graph from node callables keyed by node id."""
    missing = sorted(set(NODE_NAMES) - set(nodes))
    if missing:
        raise ValueError(f"Missing campaign graph nodes: {', '.join(missing)}")

    builder = StateGraph(CampaignGenerationState)  # ty: ignore[invalid-argument-type]
    for node_id, name in NODE_NAMES.items():
        node = guard_node(node_id, nodes[node_id], on_error)
        if node_id == "N18":
            node = _count_revision(node)
        elif node_id == "N24":
            node = _count_rerender(node)
        builder.add_node(name, cast(Any, node))
    builder.add_node(JOIN_SOURCE, cast(Any, _join), defer=True)
    builder.add_node(JOIN_RESEARCH, cast(Any, _join))

    builder.add_conditional_edges(START, route_entry, [_n("N01"), _n("N13"), _n("N25")])
    # Group A: source understanding beside org knowledge, deferred join.
    builder.add_conditional_edges(
        _n("N01"), route_after_n01, [_n("N02"), _n("N05"), END]
    )
    builder.add_conditional_edges(
        _n("N02"), _next_or_end("N02", _n("N03")), [_n("N03"), END]
    )
    builder.add_conditional_edges(
        _n("N03"), _next_or_end("N03", _n("N04")), [_n("N04"), END]
    )
    builder.add_edge(_n("N04"), JOIN_SOURCE)
    builder.add_edge(_n("N05"), JOIN_SOURCE)
    builder.add_conditional_edges(
        JOIN_SOURCE, route_after_join_source, [_n("N06"), END]
    )
    builder.add_conditional_edges(
        _n("N06"), _next_or_end("N06", _n("N07")), [_n("N07"), END]
    )
    # Group B: four research branches, explicit list join.
    builder.add_conditional_edges(
        _n("N07"), route_after_n07, [*(_n(n) for n in RESEARCH_BRANCH), END]
    )
    builder.add_edge([_n(n) for n in RESEARCH_BRANCH], JOIN_RESEARCH)
    builder.add_conditional_edges(
        JOIN_RESEARCH, route_after_join_research, [_n("N12"), END]
    )
    builder.add_conditional_edges(
        _n("N12"), _next_or_end("N12", _n("N14")), [_n("N14"), END]
    )
    builder.add_conditional_edges(
        _n("N13"), _route_gate("N13", _n("N14")), [_n("N14"), END]
    )
    # Creative: copy -> edit plan -> preflight -> evaluate -> one revision.
    builder.add_conditional_edges(
        _n("N14"), route_after_n14, [_n("N15"), _n("N17"), END]
    )
    builder.add_conditional_edges(
        _n("N15"), _next_or_end("N15", _n("N16")), [_n("N16"), END]
    )
    builder.add_conditional_edges(_n("N16"), route_after_n16, [_n("N17"), END])
    builder.add_conditional_edges(
        _n("N17"), route_after_n17, [_n("N18"), _n("N19"), _n("N20"), END]
    )
    builder.add_conditional_edges(
        _n("N18"), route_after_n18, [_n("N16"), _n("N17"), _n("N19"), _n("N20"), END]
    )
    # Render and verify.
    builder.add_conditional_edges(
        _n("N19"), _next_or_end("N19", _n("N20")), [_n("N20"), END]
    )
    builder.add_conditional_edges(
        _n("N20"), _next_or_end("N20", _n("N21")), [_n("N21"), END]
    )
    builder.add_conditional_edges(
        _n("N21"), _next_or_end("N21", _n("N22")), [_n("N22"), END]
    )
    builder.add_conditional_edges(
        _n("N22"), route_after_n22, [_n("N23"), _n("N26"), END]
    )
    builder.add_conditional_edges(
        _n("N23"), route_after_n23, [_n("N24"), _n("N26"), END]
    )
    builder.add_conditional_edges(
        _n("N24"), route_after_n24, [_n("N22"), _n("N26"), END]
    )
    builder.add_conditional_edges(
        _n("N25"), _route_gate("N25", _n("N26")), [_n("N26"), END]
    )
    builder.add_edge(_n("N26"), END)
    return builder.compile()


def stub_nodes() -> dict[str, NodeFn]:
    """No-op nodes for compiling/drawing the topology without dependencies."""

    def make(node_id: str) -> NodeFn:
        async def stub(_state: CampaignGenerationState) -> dict[str, Any]:
            return {"current_stage": node_id}

        return stub

    return {node_id: make(node_id) for node_id in NODE_NAMES}
