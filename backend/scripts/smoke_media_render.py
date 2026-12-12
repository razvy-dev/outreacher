# ruff: noqa: T201
"""Smoke-run the composed media nodes N19 -> N20 -> N21 -> (N22) -> N24.

Run from backend/ inside the backend container:

    uv run python -m scripts.smoke_media_render --dry-run
    uv run python -m scripts.smoke_media_render --live \
        --campaign-id 4eeaeb20-f6ee-4d64-8f8f-9e1ffbea55eb --short-name "Reel 06" \
        --out /tmp/smoke-render.mp4

--dry-run  No DB/S3: compiles the hand-written EDL against a synthetic lavfi
           source with the real FFmpeg compiler and caption layout.
--live     In-memory workflow persistence, real PostgreSQL session (Asset rows),
           real S3 storage, real FFmpeg; runs the real nodes plus N22 technical QA
           (``CampaignMediaValidationService``). Rendered Asset rows and S3
           objects are deleted afterwards unless ``--keep-assets``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from sqlmodel import Session, col, select

from app.core.database import engine
from app.infrastructure.storage import get_storage_service
from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
    EditScene,
    NormalizedBox,
)
from app.infrastructure.workflows.campaign_generation.media_render import (
    build_align_audio_and_captions_graph_node,
    build_compile_video_graph_node,
    build_generate_voiceover_graph_node,
    build_resolve_render_issues_graph_node,
)
from app.infrastructure.workflows.campaign_generation.media_render.captions import (
    build_caption_plan,
)
from app.infrastructure.workflows.campaign_generation.media_render.compiler import (
    FfmpegEdlCompiler,
    decide_scene_audio,
)
from app.infrastructure.workflows.campaign_generation.media_validation import (
    CampaignMediaValidationService,
)
from app.infrastructure.workflows.campaign_generation.runtime import CampaignGraphDeps
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.assets.models import Asset
from app.modules.campaign.models import Campaign
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    CountryShortInput,
    LocalizedShortDraft,
)
from app.modules.campaign_internationalization.models import (
    CampaignCountryGenerationStatus,
)
from app.modules.organization.models import Organization
from app.modules.short.models import Short


class MemoryPersistence:
    """Records attempts/artifacts in memory (no workflow tables touched)."""

    def __init__(self) -> None:
        self.attempts: list[Any] = []
        self.artifacts: list[Any] = []

    def begin_attempt(
        self, *, run: Any, node_id: str, input_hash: str, **_: Any
    ) -> Any:
        attempt = SimpleNamespace(
            id=uuid.uuid4(), node_id=node_id, input_hash=input_hash, status="running"
        )
        self.attempts.append(attempt)
        return attempt

    def save_artifact(
        self, *, run: Any, attempt: Any, payload: dict[str, Any], **kw: Any
    ) -> Any:
        attempt.status = "succeeded"
        artifact = SimpleNamespace(
            id=uuid.uuid4(),
            node_id=attempt.node_id,
            payload=payload,
            assets=kw.get("assets"),
        )
        self.artifacts.append(artifact)
        return artifact

    def fail_attempt(self, attempt: Any, *, code: str, message: str) -> None:
        attempt.status = f"failed:{code}"
        print(f"  ! {attempt.node_id} attempt failed: {code}: {message[:300]}")


DEFAULT_VOICEOVER_TEXT = (
    "Плажът те чака! Забрави за офиса, вземи най-добрите си приятели и ела "
    "на най-голямото лятно парти. Музика, слънце и вълни, всичко на едно място. "
    "Beach, Please 2027. Ще се видим ли там?"
)


def smoke_edl(asset_id: uuid.UUID) -> EditDecisionList:
    """3 source cuts (hook reordered first) + end card with CTA; 19 s total."""
    return EditDecisionList(
        strategy_id=uuid.uuid4(),
        placement_rule_version="smoke-v1",
        approved_cta="Вземи билет сега · Get your ticket now",
        scenes=[
            EditScene(
                source_asset_id=asset_id,
                source_in_ms=8000,
                source_out_ms=11000,
                output_start_ms=0,
                operation="caption",
                overlay_text="Beach, Please! 2027 — ще се видим ли там?",
                overlay_box=NormalizedBox(x=0.08, y=0.12, width=0.84, height=0.14),
                audio_action="keep",
                rationale="Hook moved to the front (reorder) with a local-language question.",
            ),
            EditScene(
                source_asset_id=asset_id,
                source_in_ms=0,
                source_out_ms=6000,
                output_start_ms=3000,
                operation="reorder",
                overlay_text="Save the date: summer 2027",
                overlay_box=NormalizedBox(x=0.08, y=0.64, width=0.84, height=0.12),
                audio_action="keep",
                rationale="Opening footage follows the hook.",
            ),
            EditScene(
                source_asset_id=asset_id,
                source_in_ms=14000,
                source_out_ms=20000,
                output_start_ms=9000,
                operation="trim",
                audio_action="keep",
                rationale="Crowd energy segment, trimmed.",
            ),
            EditScene(
                source_asset_id=asset_id,
                source_in_ms=20000,
                source_out_ms=24000,
                output_start_ms=15000,
                operation="end_card",
                audio_action="mute",
                rationale="Local end card with approved CTA over blurred footage.",
            ),
        ],
    )


def placement_n11() -> dict[str, Any]:
    return {
        "status": "verified",
        "placement": "short_form_vertical",
        "rule_set_version": "smoke-v1",
        "aspect_ratio": 0.5625,
        "min_duration_ms": 1000,
        "max_duration_ms": 60000,
        "constraints": [],
    }


def ffprobe_summary(path: Path) -> dict[str, Any]:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,size:stream=codec_type,codec_name,width,height,sample_rate,channels,duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout
    return cast(dict[str, Any], json.loads(out))


async def dry_run(out: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="smoke-media-") as tmp:
        work = Path(tmp)
        source = work / "source.mp4"
        subprocess.run(
            [
                "ffmpeg", "-v", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30:duration=26",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=26",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                str(source),
            ],
            check=True,
            timeout=120,
        )  # fmt: skip
        edl = smoke_edl(uuid.uuid4())
        plan = build_caption_plan(edl)
        print(f"caption cues: {len(plan.cues)} issues: {[i.code for i in plan.issues]}")
        render = await FfmpegEdlCompiler().compile(
            edl=edl,
            source_path=source,
            cues=plan.cues,
            audio=decide_scene_audio(edl, voiceover_available=False),
            work_dir=work,
        )
        print(render.model_dump_json(indent=2))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(render.output_path.read_bytes())
        print(json.dumps(ffprobe_summary(out), indent=2))


def _summary(node_id: str, update: dict[str, Any], started: float) -> dict[str, Any]:
    payload = update["node_outputs"][node_id]
    keys = {
        k: payload[k] for k in ("status", "reason", "video_asset_id") if k in payload
    }
    print(
        f"[{node_id}] {time.monotonic() - started:6.1f}s artifact={update['workflow_artifact_ids'][node_id]} {keys}"
    )
    return cast(dict[str, Any], payload)


async def live_run(args: argparse.Namespace) -> None:
    storage = get_storage_service()
    created_assets: list[uuid.UUID] = []
    with Session(engine) as session:
        campaign = session.get(Campaign, uuid.UUID(args.campaign_id))
        assert campaign is not None, "campaign not found"
        org = session.get(Organization, campaign.organization_id)
        assert org is not None
        short = next(
            s
            for s in session.exec(
                select(Short).where(col(Short.campaign_id) == campaign.id)
            ).all()
            if s.name.startswith(args.short_name)
        )
        source_asset = session.get(Asset, short.asset_id)
        assert source_asset is not None
        print(
            f"campaign={campaign.id} short={short.id} ({short.name}) source_asset={source_asset.id}"
        )
        generation_input = CountryGenerationInput(
            campaign_id=campaign.id,
            organization_id=org.id,
            organization_owner_id=org.user_id,
            original_text="smoke",
            source_country_name="Romania",
            source_country_code="RO",
            source_language_name="Romanian",
            source_language_code="ro",
            objective="awareness",
            product_context=[],
            target_country_code="BG",
            target_country_name="Bulgaria",
            target_language_code="bg",
            target_language_name="Bulgarian",
            shorts=[
                CountryShortInput(
                    source_short_id=short.id,
                    name=short.name,
                    date=datetime.now(UTC),
                    transcript=None,
                    storage_key=source_asset.storage_key,
                    generation_id=uuid.uuid4(),
                    status=CampaignCountryGenerationStatus.RUNNING,
                    saved_draft=LocalizedShortDraft(
                        localized_name="Beach, Please! 2027",
                        voiceover_text=args.voiceover_text,
                        rationale="Smoke fixture narration for N19.",
                    ),
                )
            ],
            generation_id=uuid.uuid4(),
            focus_short_id=short.id,
        )
        state: CampaignGenerationState = {
            "generation_input": generation_input,
            "workflow_run_id": uuid.uuid4(),
            "workflow_artifact_ids": {"N14": uuid.uuid4()},
            "node_outputs": {
                "N14": {"voiceover_text": args.voiceover_text},
                "N11": placement_n11(),
                "N15": {
                    "edit_decision_list": smoke_edl(source_asset.id).model_dump(
                        mode="json"
                    )
                },
            },
        }
        persistence = MemoryPersistence()
        with tempfile.TemporaryDirectory(prefix="smoke-media-run-") as tmp:
            deps = CampaignGraphDeps(
                session=session,
                persistence=cast(Any, persistence),
                run=cast(Any, SimpleNamespace(id=state["workflow_run_id"])),
                ai=cast(Any, None),
                ai_provider="none",
                ai_model="none",
                gemini_api_key=None,
                storage=storage,
                prompts=cast(Any, None),
                work_dir=Path(tmp),
            )

            def merge(update: dict[str, Any]) -> None:
                state["node_outputs"] = {
                    **state["node_outputs"],
                    **update["node_outputs"],
                }
                state["workflow_artifact_ids"] = {
                    **state["workflow_artifact_ids"],
                    **update["workflow_artifact_ids"],
                }

            try:
                for node_id, factory in (
                    ("N19", build_generate_voiceover_graph_node),
                    ("N20", build_align_audio_and_captions_graph_node),
                    ("N21", build_compile_video_graph_node),
                ):
                    started = time.monotonic()
                    update = await factory(deps)(state)
                    merge(update)
                    payload = _summary(node_id, update, started)
                    if node_id == "N19" and payload.get("audio"):
                        created_assets.append(uuid.UUID(payload["audio"]["asset_id"]))
                    if payload.get("video_asset_id"):
                        created_assets.append(uuid.UUID(payload["video_asset_id"]))
                    if args.stop_after == node_id:
                        print(json.dumps(payload, indent=2, default=str)[:3000])
                        return
                n20 = state["node_outputs"]["N20"]
                print(
                    f"  N20 audio plan: {n20['audio_plan']['mode']} — {n20['audio_plan']['label']}"
                )
                for cue in n20["captions"]:
                    print(
                        f"  cue {cue['kind']:8} {cue['start_ms']:>6}-{cue['end_ms']:<6} cps={cue['reading_speed_cps']} {cue['text']!r}"
                    )
                print(f"  N20 issues: {[i['code'] for i in n20['issues']]}")
                n21 = state["node_outputs"]["N21"]
                if n21.get("status") != "rendered":
                    print(json.dumps(n21, indent=2, default=str))
                    return
                print(
                    f"  N21 video: {n21['video']} drift={n21['render']['audio_video_drift_ms']}ms"
                )

                started = time.monotonic()
                qa = await CampaignMediaValidationService(
                    session
                ).validate_render_technically(state)
                qa_payload = qa.model_dump(mode="json")
                state["node_outputs"] = {**state["node_outputs"], "N22": qa_payload}
                print(
                    f"[N22] {time.monotonic() - started:6.1f}s status={qa.status} critical={qa.critical_issues} warnings={qa.warnings}"
                )
                for check in qa.checks:
                    print(f"  check {check.key:28} {check.status:8} {check.message}")
                state["node_outputs"] = {
                    **state["node_outputs"],
                    "N23": {"status": "unavailable", "reason": "smoke_not_run"},
                }

                started = time.monotonic()
                update = await build_resolve_render_issues_graph_node(deps)(state)
                merge(update)
                n24 = _summary("N24", update, started)
                print(
                    f"  N24 attempts={n24.get('attempts')} fixes={n24.get('fixes')} warnings={n24.get('warnings')}"
                )
                if (
                    n24.get("video_asset_id")
                    and n24["video_asset_id"] != n21["video_asset_id"]
                ):
                    created_assets.append(uuid.UUID(n24["video_asset_id"]))

                final_id = uuid.UUID(n24.get("video_asset_id") or n21["video_asset_id"])
                final_asset = session.get(Asset, final_id)
                assert final_asset is not None
                data = await storage.download_bytes(key=final_asset.storage_key)
                out = Path(args.out)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(data)
                print(f"saved {out} ({len(data)} bytes)")
                print(json.dumps(ffprobe_summary(out), indent=2))
                print(
                    f"attempts: {[(a.node_id, a.status) for a in persistence.attempts]}"
                )
            finally:
                if not args.keep_assets:
                    for asset_id in created_assets:
                        asset = session.get(Asset, asset_id)
                        if asset is None:
                            continue
                        await storage.delete(key=asset.storage_key)
                        session.delete(asset)
                        session.commit()
                        print(f"cleanup: deleted asset row + S3 object {asset_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--campaign-id")
    parser.add_argument("--short-name", default="Reel 06")
    parser.add_argument("--out", default="/tmp/smoke-render.mp4")
    parser.add_argument("--keep-assets", action="store_true")
    parser.add_argument(
        "--voiceover-text",
        default=DEFAULT_VOICEOVER_TEXT,
        help="Localized (Bulgarian) narration fed to N19 as N14's voiceover_text.",
    )
    parser.add_argument("--stop-after", choices=["N19", "N20"], default=None)
    args = parser.parse_args()
    if args.dry_run:
        asyncio.run(dry_run(Path(args.out)))
        return
    if not args.campaign_id:
        parser.error("--live requires --campaign-id")
    asyncio.run(live_run(args))


if __name__ == "__main__":
    main()
