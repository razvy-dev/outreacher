# ruff: noqa: T201
"""Fast routing check for the minimal-change render shapes (WP3).

Compiles ``compose_campaign_graph`` with scripted stub nodes (no DB, no
providers, no network) and prints the visited node order per scenario S1-S7 of
docs/plans/sebi/minimal-change-localization-plan.md section 5, plus the
text-only route. Also asserts the pure ``render_gates`` predicates on dict
states, including missing keys and an old N03 payload without ``speech_kind``.

Usage (from ``backend/``)::

    uv run python scripts/check_minimal_change_routing.py --dry-run

``--dry-run`` is the only mode: the routing is deterministic and uses no
provider. Exit code 1 when any scenario or predicate check fails.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from types import SimpleNamespace
from typing import Any

from app.infrastructure.workflows.campaign_generation import render_gates as gates
from app.infrastructure.workflows.campaign_generation.topology import (
    NODE_NAMES,
    RECURSION_LIMIT,
    NodeFn,
    compose_campaign_graph,
    stub_nodes,
)

POST_N18 = ("N19", "N20", "N21", "N22", "N23", "N24", "N25", "N26")
FULL = ["N19", "N20", "N21", "N22", "N23", "N24", "N25", "N26"]
NO_VOICE = ["N20", "N21", "N22", "N23", "N24", "N25", "N26"]
NO_CHANGE = ["N20", "N21", "N22", "N25", "N26"]


def seg(kind: str | None, language: str = "en") -> dict[str, Any]:
    item: dict[str, Any] = {"language": language, "text": "x"}
    if kind is not None:
        item["speech_kind"] = kind
    return item


def n03(
    kinds: list[str | None], *, music: bool, language: str = "en"
) -> dict[str, Any]:
    return {
        "speech_segments": [seg(k, language) for k in kinds],
        "music_present": music,
        "lyrics_present": "singing" in kinds,
    }


def n14(*, voice: bool) -> dict[str, Any]:
    return {
        "voiceover_required": voice,
        "voiceover_text": "Compra acum" if voice else None,
    }


def n15(*, voice: bool, no_change: bool) -> dict[str, Any]:
    return {
        "status": "no_change" if no_change else "valid",
        "edit_rules": {
            "no_change": no_change,
            "audio_plan": {"voiceover_required": voice, "reason": "scripted"},
        },
    }


# name -> (node_outputs for N03/N14/N15, expected nodes after N18)
SCENARIOS: dict[str, tuple[dict[str, Any], list[str]]] = {
    "S1 singing, no localizable text": (
        {
            "N03": n03(["singing", "singing"], music=True),
            "N14": n14(voice=False),
            "N15": n15(voice=False, no_change=True),
        },
        NO_CHANGE,
    ),
    "S1b singing + source-language caption": (
        {
            "N03": n03(["singing"], music=True),
            "N14": n14(voice=False),
            "N15": n15(voice=False, no_change=False),
        },
        NO_VOICE,
    ),
    "S2 talking head, direct address": (
        {
            "N03": n03(["direct_address"], music=False),
            "N14": n14(voice=True),
            "N15": n15(voice=True, no_change=False),
        },
        FULL,
    ),
    "S3 already in target language": (
        {
            "N03": n03(["direct_address"], music=False, language="ro"),
            "N14": n14(voice=False),
            "N15": n15(voice=False, no_change=True),
        },
        NO_CHANGE,
    ),
    "S4 price/URL replacement only": (
        {
            "N03": n03([], music=True),
            "N14": n14(voice=False),
            "N15": n15(voice=False, no_change=False),
        },
        NO_VOICE,
    ),
    "S5 strategy conflict, text kept": (
        {
            "N03": n03([], music=False),
            "N14": n14(voice=False),
            "N15": {
                **n15(voice=False, no_change=True),
                "strategy_conflicts": ["kept"],
            },
        },
        NO_CHANGE,
    ),
    "S6 song with direct-address intro": (
        {
            "N03": n03(["direct_address", "singing", "singing"], music=True),
            "N14": n14(voice=True),
            "N15": n15(voice=True, no_change=False),
        },
        NO_VOICE,
    ),
    "S7 legacy N03 (no speech_kind) + music": (
        {
            "N03": n03([None, None], music=True),
            "N14": n14(voice=True),
            "N15": n15(voice=True, no_change=False),
        },
        NO_VOICE,
    ),
    "S8 no_change flag but voiceover needed": (
        {
            "N03": n03(["direct_address"], music=False),
            "N14": n14(voice=True),
            "N15": n15(voice=True, no_change=True),
        },
        FULL,
    ),
}


def scripted_nodes(outputs: dict[str, Any], visited: list[str]) -> dict[str, NodeFn]:
    nodes = stub_nodes()

    def scripted(node_id: str, payload: dict[str, Any]) -> NodeFn:
        async def node(_state: Any) -> dict[str, Any]:
            visited.append(node_id)
            return {"current_stage": node_id, "node_outputs": {node_id: payload}}

        return node

    for node_id in NODE_NAMES:
        payload: dict[str, Any] = outputs.get(node_id, {"status": "ok"})
        if node_id == "N16":
            payload = {"status": "valid"}
        elif node_id == "N17":
            payload = {"status": "valid"}
        elif node_id == "N18":
            payload = {"status": "not_needed"}
        elif node_id in {"N22", "N24"}:
            payload = {"status": "passed"}
        nodes[node_id] = scripted(node_id, payload)
    return nodes


async def run(outputs: dict[str, Any], *, video: bool) -> list[str]:
    visited: list[str] = []
    graph = compose_campaign_graph(scripted_nodes(outputs, visited))
    # Each scripted node publishes its fixed payload, so N03/N14/N15 carry the
    # scenario signals by the time the routers read them (stub N25 never waits).
    state: dict[str, Any] = {
        "generation_input": SimpleNamespace(shorts=[object()] if video else []),
        "node_outputs": {},
    }
    await graph.ainvoke(state, config={"recursion_limit": RECURSION_LIMIT})
    return visited


def after_n18(visited: list[str]) -> list[str]:
    index = max(i for i, n in enumerate(visited) if n == "N18")
    return visited[index + 1 :]


def check_predicates() -> list[str]:
    failures: list[str] = []

    def expect(label: str, got: object, want: object) -> None:
        if got != want:
            failures.append(f"{label}: got {got!r}, want {want!r}")

    empty: Any = {}
    expect("empty voiceover_needed", gates.voiceover_needed(empty), False)
    expect("empty is_no_change", gates.is_no_change(empty), False)
    expect("empty voice_mode", gates.voice_mode(empty), "none")
    expect("empty audio_plan", gates.audio_plan(empty), {})
    expect("empty singing", gates.source_has_singing(empty), False)
    expect("empty script", gates.voiceover_script(empty), None)
    junk: Any = {"node_outputs": {"N03": "x", "N14": [], "N15": {"edit_rules": 3}}}
    expect("junk voiceover_needed", gates.voiceover_needed(junk), False)
    expect("junk is_no_change", gates.is_no_change(junk), False)
    legacy: Any = {"node_outputs": {"N03": n03([None], music=True)}}
    expect("legacy music singing", gates.source_has_singing(legacy), True)
    legacy_speech: Any = {"node_outputs": {"N03": n03([None], music=False)}}
    expect("legacy no music singing", gates.source_has_singing(legacy_speech), False)
    ws: Any = {"node_outputs": {"N14": {"voiceover_script": "  hi  "}}}
    expect("script strip/alias", gates.voiceover_script(ws), "hi")
    for name, (outputs, _) in SCENARIOS.items():
        state: Any = {"node_outputs": outputs}
        needed = gates.voiceover_needed(state)
        reason = gates.voiceover_skip_reason(state)
        expect(f"{name} reason/needed", (needed, reason == ""), (needed, needed))
    s6: Any = {"node_outputs": SCENARIOS["S6 song with direct-address intro"][0]}
    expect("S6 reason", gates.voiceover_skip_reason(s6), "source_audio_is_music")
    s1: Any = {"node_outputs": SCENARIOS["S1 singing, no localizable text"][0]}
    expect("S1 reason", gates.voiceover_skip_reason(s1), "source_audio_is_music")
    return failures


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run", action="store_true", help="stub nodes only (the only mode)"
    )
    parser.parse_args()

    failures = check_predicates()
    print(f"predicates: {'OK' if not failures else 'FAILED'}")
    for scenario, (outputs, expected) in SCENARIOS.items():
        visited = await run(outputs, video=True)
        got = after_n18(visited)
        ok = got == expected
        if not ok:
            failures.append(f"{scenario}: route {got} != {expected}")
        print(f"{'OK  ' if ok else 'FAIL'} {scenario}: {' -> '.join(got)}")

    text_only = await run(SCENARIOS["S2 talking head, direct address"][0], video=False)
    expected_text = ["N01", "N05", "N06", "N07", "N08", "N09", "N10", "N11", "N12"]
    expected_text += ["N13", "N14", "N17", "N18", "N17"]
    ok = sorted(set(text_only)) == sorted(set(expected_text)) and not any(
        n in text_only for n in POST_N18
    )
    if not ok:
        failures.append(f"text-only route unexpected: {text_only}")
    print(f"{'OK  ' if ok else 'FAIL'} text-only: {' -> '.join(text_only)}")

    for failure in failures:
        print(f"FAILURE {failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
