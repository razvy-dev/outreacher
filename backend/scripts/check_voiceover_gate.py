# ruff: noqa: T201
"""Fast contract check for the N19 voiceover gate (minimal-change WP4).

Run from backend/:

    uv run python -m scripts.check_voiceover_gate --dry-run

--dry-run  No DB, S3 or TTS provider: in-memory persistence, a fake TTS client.
           Asserts that a skipped N19 returns the C7 payload, writes one
           artifact with no warnings, and never reads provider settings or
           builds a TTS client; and that a needed voiceover still reaches the
           provider chain (unavailable only when it cannot be produced).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import tempfile
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from app.infrastructure.workflows.campaign_generation.media_render import (
    voiceover_node,
)
from app.infrastructure.workflows.campaign_generation.runtime import CampaignGraphDeps
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

SCRIPT = "Plajul te asteapta! Vino la Beach, Please 2027."
SKIP_KEYS = {"status", "audio_action", "reason", "message"}


class MemoryPersistence:
    def __init__(self) -> None:
        self.artifacts: list[Any] = []
        self.failed: list[str] = []

    def begin_attempt(self, *, node_id: str, **_: Any) -> Any:
        return SimpleNamespace(id=uuid.uuid4(), node_id=node_id)

    def save_artifact(self, *, attempt: Any, payload: dict[str, Any], **kw: Any) -> Any:
        artifact = SimpleNamespace(
            id=uuid.uuid4(),
            node_id=attempt.node_id,
            payload=payload,
            warnings=kw.get("warnings") or [],
            assets=kw.get("assets"),
            input_artifact_ids=[],
        )
        self.artifacts.append(artifact)
        return artifact

    def fail_attempt(self, attempt: Any, *, code: str, message: str) -> None:
        self.failed.append(code)


class FakeTtsClient:
    async def synthesize(self, text: str, *, config: Any) -> Any:
        raise AssertionError("synthesize must not be reached in the check")

    async def aclose(self) -> None:
        return None


class Spy:
    """Counts every touch of the provider layer."""

    def __init__(self) -> None:
        self.client_builds = 0
        self.setup_reads = 0

    def build_client(self, name: str, api_key: str | None) -> FakeTtsClient:
        self.client_builds += 1
        return FakeTtsClient()

    def provider_chain(self) -> list[str]:
        self.setup_reads += 1
        return ["openai"]

    def provider_setup(self, provider: str, language: str) -> Any:
        self.setup_reads += 1
        return voiceover_node._ProviderSetup(provider, "fake-key", "m", "alloy", True)


def seg(kind: str) -> dict[str, Any]:
    return {"start_ms": 0, "end_ms": 1000, "text": "x", "speech_kind": kind}


def n15(*, required: bool, reason: str = "plan reason") -> dict[str, Any]:
    return {
        "status": "valid",
        "edit_rules": {
            "no_change": False,
            "audio_plan": {"voiceover_required": required, "reason": reason},
        },
    }


def make_state(
    *,
    n03: dict[str, Any],
    n14: dict[str, Any],
    n15_out: dict[str, Any],
    legacy_draft: bool = False,
) -> CampaignGenerationState:
    short = SimpleNamespace(
        source_short_id=uuid.uuid4(),
        saved_draft=(
            SimpleNamespace(voiceover_text="LEGACY STALE NARRATION")
            if legacy_draft
            else None
        ),
    )
    generation_input = SimpleNamespace(
        organization_id=uuid.uuid4(),
        target_language_code="ro",
        focus_short_id=short.source_short_id,
        shorts=[short],
    )
    return cast(
        CampaignGenerationState,
        {
            "generation_input": generation_input,
            "short_drafts": {},
            "workflow_artifact_ids": {"N14": uuid.uuid4(), "N03": uuid.uuid4()},
            "node_outputs": {"N03": n03, "N14": n14, "N15": n15_out},
        },
    )


async def run_node(
    state: CampaignGenerationState,
) -> tuple[dict[str, Any], MemoryPersistence]:
    persistence = MemoryPersistence()
    with tempfile.TemporaryDirectory() as tmp:
        deps = cast(
            CampaignGraphDeps,
            SimpleNamespace(
                persistence=persistence, run=SimpleNamespace(), work_dir=Path(tmp)
            ),
        )
        node = voiceover_node.build_generate_voiceover_graph_node(deps)
        update = await node(state)
    return update, persistence


def patch(name: str, value: Any) -> None:
    """Replace a module attribute of the node under test."""
    setattr(voiceover_node, name, value)


def check(cond: bool, label: str, failures: list[str]) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {label}")
    if not cond:
        failures.append(label)


async def main() -> int:
    spy = Spy()
    patch("build_tts_client", spy.build_client)
    patch("_provider_chain", spy.provider_chain)
    patch("_provider_setup", spy.provider_setup)

    direct = {"speech_segments": [seg("direct_address")], "music_present": False}
    skip_cases: list[tuple[str, CampaignGenerationState, str, str | None]] = [
        (
            "singing only",
            make_state(
                n03={"speech_segments": [seg("singing")], "music_present": True},
                n14={"voiceover_required": True, "voiceover_text": SCRIPT},
                n15_out=n15(required=True),
            ),
            "source_audio_is_music",
            "plan reason",
        ),
        (
            "music only, no speech",
            make_state(
                n03={"speech_segments": [], "music_present": True},
                n14={"voiceover_required": True, "voiceover_text": SCRIPT},
                n15_out=n15(required=True),
            ),
            "source_audio_is_music",
            "plan reason",
        ),
        (
            "singing plus direct address",
            make_state(
                n03={
                    "speech_segments": [seg("direct_address"), seg("singing")],
                    "music_present": True,
                },
                n14={"voiceover_required": True, "voiceover_text": SCRIPT},
                n15_out=n15(required=True),
            ),
            "source_audio_is_music",
            "plan reason",
        ),
        (
            "direct address, voiceover_required=false",
            make_state(
                n03=direct,
                n14={"voiceover_required": False, "voiceover_text": None},
                n15_out=n15(required=False, reason="no translation needed"),
            ),
            "not_required_by_audio_plan",
            "no translation needed",
        ),
        (
            "legacy saved_draft, N14 voiceover_text None",
            make_state(
                n03=direct,
                n14={"voiceover_required": True, "voiceover_text": None},
                n15_out=n15(required=True),
                legacy_draft=True,
            ),
            "no_script",
            "plan reason",
        ),
        (
            "no N15 at all (missing keys read as no voiceover)",
            make_state(n03=direct, n14={}, n15_out={}),
            "not_required_by_audio_plan",
            None,
        ),
    ]
    failures: list[str] = []
    for label, state, reason, message in skip_cases:
        print(f"[skip] {label}")
        before = (spy.client_builds, spy.setup_reads)
        update, persistence = await run_node(state)
        payload = update["node_outputs"]["N19"]
        print(f"       payload={payload}")
        check(payload["status"] == "skipped", "status == skipped", failures)
        check(set(payload) == SKIP_KEYS, "payload keys exactly C7 (no audio)", failures)
        check(payload["audio_action"] == "keep_source_audio", "audio_action", failures)
        check(payload["reason"] == reason, f"reason == {reason}", failures)
        check(payload["message"] == message, f"message == {message!r}", failures)
        check(len(persistence.artifacts) == 1, "one artifact persisted", failures)
        check(
            persistence.artifacts[0].warnings == [] and not persistence.failed,
            "no warnings, no failed attempt",
            failures,
        )
        check(
            (spy.client_builds, spy.setup_reads) == before,
            "no TTS client built, no provider setup read",
            failures,
        )
        check(
            "N19" in update["workflow_artifact_ids"], "artifact id returned", failures
        )

    print("[needed] direct address with script reaches the provider chain")
    state = make_state(
        n03=direct,
        n14={"voiceover_required": True, "voiceover_text": SCRIPT},
        n15_out=n15(required=True),
    )

    async def failing_generate(*_: Any, **__: Any) -> Any:
        raise RuntimeError("fake provider failure")

    patch("generate_voiceover", failing_generate)
    builds_before = spy.client_builds
    update, persistence = await run_node(state)
    payload = update["node_outputs"]["N19"]
    print(f"       payload={payload}")
    check(spy.client_builds == builds_before + 1, "TTS client built once", failures)
    check(payload["status"] == "unavailable", "status == unavailable", failures)
    check(payload["reason"] == "tts_provider_failed", "reason", failures)

    print("[needed] no provider key: unavailable names the consequence")

    def no_key(provider: str, _language: str) -> Any:
        return voiceover_node._ProviderSetup(provider, None, "m", "alloy", True)

    patch("_provider_setup", no_key)
    update, persistence = await run_node(state)
    payload = update["node_outputs"]["N19"]
    check(payload["reason"] == "tts_not_configured", "tts_not_configured", failures)
    check("reviewer decision needed" in payload["message"], "message", failures)
    check(
        persistence.artifacts[0].warnings == ["N19 unavailable: tts_not_configured"],
        "warning present only when a voiceover was needed",
        failures,
    )

    print()
    if failures:
        print(f"FAILED ({len(failures)}): {failures}")
        return 1
    print("OK: N19 gate contract holds")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    parse_args()
    sys.exit(asyncio.run(main()))
