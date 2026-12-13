# ruff: noqa: T201
"""Smoke-run the media-analysis graph nodes N02 / N03 / N23.

Run from backend/ (inside the backend container):
    uv run python -m scripts.smoke_media_analysis --dry-run
    uv run python -m scripts.smoke_media_analysis --live \
        --campaign-id 4eeaeb20-f6ee-4d64-8f8f-9e1ffbea55eb [--short-id <uuid>]

--dry-run: no network, no DB. Exercises the ``unavailable`` paths (text-only
run, no render, no provider key) and the provider-output normalizers on a
canned response.
--live: reads one real Short + Asset from PostgreSQL (read-only), downloads it
from real storage, calls real Gemini. Persistence is an in-memory fake, so no
workflow rows are created. N23 reviews the SOURCE video as a stand-in render.
Prints counts/tokens only (no transcript text).
"""

from __future__ import annotations

import argparse
import asyncio
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from sqlmodel import Session, col, select

from app.core.config import settings
from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.media_analysis import (
    build_inspect_source_media_graph_node,
    build_review_render_semantically_graph_node,
    build_transcribe_and_ocr_graph_node,
)
from app.infrastructure.workflows.campaign_generation.media_analysis.contracts import (
    WireRenderReview,
    WireTranscriptOcr,
    indexed_scene_candidates,
    normalize_render_review,
    normalize_transcript_ocr,
    normalize_visual_scene_observations,
)
from app.infrastructure.workflows.campaign_generation.models import (
    AttemptStatus,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
    WorkflowStatus,
)
from app.infrastructure.workflows.campaign_generation.runtime import CampaignGraphDeps
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    CountryShortInput,
)
from app.modules.campaign_internationalization.models import (
    CampaignCountryGenerationStatus,
)


class FakeArtifact:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.id = uuid.uuid4()
        self.payload = payload


class FakePersistence:
    """In-memory stand-in for WorkflowPersistence (begin/save/fail only)."""

    def __init__(self) -> None:
        self.attempts: list[CampaignWorkflowAttempt] = []
        self.artifacts: list[FakeArtifact] = []

    def begin_attempt(
        self,
        *,
        run: CampaignWorkflowRun,
        node_id: str,
        input_hash: str,
        input_artifact_ids: list[uuid.UUID] | None = None,
        service_version: str = "1",
    ) -> CampaignWorkflowAttempt:
        attempt = CampaignWorkflowAttempt(
            run_id=run.id,
            organization_id=run.organization_id,
            campaign_id=run.campaign_id,
            generation_id=run.generation_id,
            country_code=run.country_code,
            node_id=node_id,
            attempt=1 + sum(a.node_id == node_id for a in self.attempts),
            status=AttemptStatus.RUNNING,
            input_hash=input_hash,
            input_artifact_ids=[str(i) for i in input_artifact_ids or []],
            service_version=service_version,
        )
        self.attempts.append(attempt)
        return attempt

    def save_artifact(
        self,
        *,
        run: CampaignWorkflowRun,
        attempt: CampaignWorkflowAttempt,
        payload: dict[str, Any],
        schema_version: str,
        **kw: Any,
    ) -> FakeArtifact:
        canonical_hash(payload)  # same JSON-serializability check as production
        artifact = FakeArtifact(payload)
        self.artifacts.append(artifact)
        attempt.status = AttemptStatus.SUCCEEDED
        attempt.output_artifact_ids = [str(artifact.id)]
        attempt.provider = kw.get("provider")
        attempt.model_version = kw.get("model_version")
        attempt.prompt_id = kw.get("prompt_id")
        attempt.prompt_hash = kw.get("prompt_hash")
        attempt.usage = kw.get("usage") or {}
        return artifact

    def fail_attempt(
        self, attempt: CampaignWorkflowAttempt, *, code: str, message: str
    ) -> None:
        attempt.status = AttemptStatus.FAILED
        attempt.error = {"code": code, "message": message}


class NoopSession:
    def rollback(self) -> None:
        pass

    def exec(self, *_a: Any, **_k: Any) -> Any:
        class _R:
            def first(self) -> None:
                return None

        return _R()


def _run(org_id: uuid.UUID, campaign_id: uuid.UUID) -> CampaignWorkflowRun:
    return CampaignWorkflowRun(
        organization_id=org_id,
        campaign_id=campaign_id,
        generation_id=uuid.uuid4(),
        country_code="DE",
        input_hash="0" * 64,
        snapshot={},
        status=WorkflowStatus.RUNNING,
    )


def _deps(
    session: Any,
    persistence: FakePersistence,
    run: CampaignWorkflowRun,
    storage: Any,
    work_dir: Path,
    gemini_key: str | None,
    model: str | None = None,
) -> CampaignGraphDeps:
    return CampaignGraphDeps(
        session=session,
        persistence=cast(Any, persistence),
        run=run,
        ai=cast(Any, None),
        ai_provider="gemini" if model else settings.AI_PROVIDER,
        ai_model=model or settings.AI_MODEL,
        gemini_api_key=gemini_key,
        storage=storage,
        prompts=FileCampaignGenerationPromptService(),
        work_dir=work_dir,
    )


def _generation_input(
    org_id: uuid.UUID,
    campaign_id: uuid.UUID,
    text: str,
    shorts: list[CountryShortInput],
) -> CountryGenerationInput:
    return CountryGenerationInput(
        campaign_id=campaign_id,
        organization_id=org_id,
        organization_owner_id=uuid.uuid4(),
        original_text=text,
        source_country_name="Romania",
        source_country_code="RO",
        source_language_name="Romanian",
        source_language_code="ro",
        objective="Sell festival tickets",
        product_context=[],
        target_country_code="DE",
        target_country_name="Germany",
        target_language_code="de",
        target_language_name="German",
        shorts=shorts,
        generation_id=uuid.uuid4(),
        focus_short_id=shorts[0].source_short_id if shorts else None,
    )


def _status(persistence: FakePersistence, node_id: str) -> str:
    attempt = [a for a in persistence.attempts if a.node_id == node_id][-1]
    err = f" error={attempt.error}" if attempt.error else ""
    return f"attempt={attempt.status.value}{err}"


async def dry_run() -> None:
    persistence = FakePersistence()
    org, camp = uuid.uuid4(), uuid.uuid4()
    run = _run(org, camp)
    with tempfile.TemporaryDirectory() as tmp:
        deps = _deps(NoopSession(), persistence, run, None, Path(tmp), None)
        state: CampaignGenerationState = {
            "generation_input": _generation_input(org, camp, "text only", []),
            "node_outputs": {},
        }
        for name, factory in (
            ("N02", build_inspect_source_media_graph_node),
            ("N03", build_transcribe_and_ocr_graph_node),
            ("N23", build_review_render_semantically_graph_node),
        ):
            update = await factory(deps)(state)
            print(name, update["node_outputs"][name], _status(persistence, name))

        # Short + render present but no Gemini key -> provider_unavailable (no I/O).
        short = CountryShortInput(
            source_short_id=uuid.uuid4(),
            name="fixture",
            date=datetime.now(UTC),
            transcript=None,
            storage_key="fixture/source.mp4",
            generation_id=uuid.uuid4(),
            status=CampaignCountryGenerationStatus.RUNNING,
        )
        keyless: CampaignGenerationState = {
            "generation_input": _generation_input(org, camp, "fixture", [short]),
            "node_outputs": {"N21": {"video": {"asset_id": str(uuid.uuid4())}}},
        }
        for name, factory in (
            ("N03", build_transcribe_and_ocr_graph_node),
            ("N23", build_review_render_semantically_graph_node),
        ):
            update = await factory(deps)(keyless)
            print(name, update["node_outputs"][name], _status(persistence, name))

    wire = WireTranscriptOcr.model_validate(
        {
            "detected_language": "ro",
            "speech_present": True,
            "music_present": True,
            "speech_segments": [
                {
                    "start_ms": 0,
                    "end_ms": 1500,
                    "text": "Salut",
                    "language": "ro",
                    "confidence": 0.9,
                    "speech_kind": "direct_address",
                },
                {"start_ms": 1500, "end_ms": 1400, "text": "bad", "confidence": 0.9},
                {
                    "start_ms": 2000,
                    "end_ms": 3000,
                    "text": "[unintelligible]",
                    "confidence": 0.2,
                    "unintelligible": True,
                },
                {
                    "start_ms": 3000,
                    "end_ms": 5000,
                    "text": "Get your tickets tonight",
                    "language": "en",
                    "confidence": 0.9,
                    "speech_kind": "singing",
                },
            ],
            "on_screen_text": [
                {
                    "text": "BEACH, PLEASE!",
                    "start_ms": 0,
                    "end_ms": 4000,
                    "x": 0.9,
                    "y": 0.1,
                    "width": 0.4,
                    "height": 0.1,
                    "confidence": 0.95,
                },
            ],
            "visual_scene_observations": [
                {
                    "scene_id": "scene-1",
                    "start_ms": 0,
                    "end_ms": 5000,
                    "observable_actions": [
                        "A hand rotates a small bottle toward the camera"
                    ],
                    "visible_products": [
                        {
                            "description": "small blue bottle with a white label",
                            "brand_or_label": "label illegible",
                            "demonstration": "bottle is opened and dispensed onto a sponge",
                            "confidence": 0.82,
                        }
                    ],
                    "demonstrations": [
                        "liquid is dispensed onto a sponge and spread on a surface"
                    ],
                    "salient_visual_context": ["close-up tabletop shot, bright lighting"],
                    "confidence": 0.86,
                },
                {
                    "scene_id": "scene-2",
                    "start_ms": 5000,
                    "end_ms": 10000,
                    "observable_actions": [],
                    "visible_products": [],
                    "demonstrations": [],
                    "salient_visual_context": [],
                    "confidence": 0.4,
                    "missing_reason": "scene too dark to verify actions",
                },
            ],
        }
    )
    norm = normalize_transcript_ocr(wire, duration_ms=10_000)
    scene_candidates = indexed_scene_candidates(
        [
            {"start_ms": 0, "end_ms": 5000},
            {"start_ms": 5000, "end_ms": 10000},
        ],
        duration_ms=10_000,
    )
    visual = normalize_visual_scene_observations(
        wire.visual_scene_observations,
        scene_candidates=scene_candidates,
        duration_ms=10_000,
    )
    print(
        "N03 visual normalize:",
        len(visual.observations),
        "observations,",
        [item.status for item in visual.coverage],
        "coverage,",
        visual.dropped_items,
        "dropped",
    )
    print(
        "N03 normalize:",
        len(norm.speech_segments),
        "segments,",
        len(norm.core.low_confidence_spans),
        "low-confidence,",
        norm.dropped_items,
        "dropped, box width",
        round(norm.core.on_screen_text[0].width, 3),
        "| transcript",
        len(norm.core.transcript),
        "speech_kinds",
        norm.speech_kinds,
        "lyrics_present",
        norm.lyrics_present,
        "speech_present",
        norm.speech_present,
    )
    review = normalize_render_review(
        WireRenderReview.model_validate(
            {
                "summary": "s",
                "issues": [
                    {
                        "time_ms": 1200,
                        "severity": "major",
                        "category": "caption_error",
                        "description": "d",
                        "confidence": 0.7,
                    },
                    {
                        "time_ms": 1,
                        "severity": "warning",
                        "category": "x",
                        "description": "d",
                        "confidence": 1,
                    },
                ],
            }
        ),
        duration_ms=10_000,
    )
    print(
        "N23 normalize:", review.status, len(review.issues), "issues", review.warnings
    )


async def live(
    campaign_id: uuid.UUID, short_id: uuid.UUID | None, model: str | None
) -> None:
    from app.core.database import engine
    from app.infrastructure.storage import get_storage_service
    from app.modules.assets.models import Asset
    from app.modules.short.models import Short

    key = (
        settings.GEMINI_API_KEY.get_secret_value() if settings.GEMINI_API_KEY else None
    )
    with Session(engine) as session:
        query = (
            select(Short, Asset)
            .join(Asset, col(Asset.id) == col(Short.asset_id))
            .where(col(Short.campaign_id) == campaign_id)
        )
        if short_id:
            query = query.where(col(Short.id) == short_id)
        row = session.exec(query.order_by(col(Short.name))).first()
        if row is None:
            raise SystemExit("No Short found for that campaign.")
        short, asset = row
        print(
            f"short={short.id} name={short.name!r} asset={asset.id} size={asset.size}"
        )
        short_input = CountryShortInput(
            source_short_id=short.id,
            name=short.name,
            date=short.date or datetime.now(UTC),
            transcript=short.transcript,
            storage_key=asset.storage_key,
            generation_id=uuid.uuid4(),
            status=CampaignCountryGenerationStatus.RUNNING,
        )
        persistence = FakePersistence()
        run = _run(asset.organization_id, campaign_id)
        with tempfile.TemporaryDirectory() as tmp:
            deps = _deps(
                session, persistence, run, get_storage_service(), Path(tmp), key, model
            )
            state: dict[str, Any] = {
                "generation_input": _generation_input(
                    asset.organization_id,
                    campaign_id,
                    "Beach, Please! 2027",
                    [short_input],
                ),
                "node_outputs": {},
                "workflow_artifact_ids": {},
            }

            async def step(node_id: str, factory: Any) -> dict[str, Any]:
                started = time.monotonic()
                update = await factory(deps)(cast(CampaignGenerationState, state))
                elapsed = time.monotonic() - started
                if "stage_errors" in update:
                    print(node_id, "STAGE ERROR", update["stage_errors"])
                    return {}
                state["node_outputs"].update(update["node_outputs"])
                state["workflow_artifact_ids"].update(update["workflow_artifact_ids"])
                attempt = [a for a in persistence.attempts if a.node_id == node_id][-1]
                print(
                    f"\n[{node_id}] {_status(persistence, node_id)} elapsed={elapsed:.1f}s "
                    f"provider={attempt.provider} model={attempt.model_version} "
                    f"prompt={attempt.prompt_id} hash={(attempt.prompt_hash or '')[:12]}"
                )
                if attempt.usage:
                    print(f"  usage={attempt.usage}")
                return cast(dict[str, Any], update["node_outputs"][node_id])

            n02 = await step("N02", build_inspect_source_media_graph_node)
            if n02:
                print(
                    f"  status={n02.get('status')} duration_ms={n02.get('duration_ms')} "
                    f"{n02.get('width')}x{n02.get('height')} fps={n02.get('fps')} "
                    f"audio={n02.get('has_audio')} scenes={len(n02.get('scene_candidates', []))} "
                    f"asset_match={n02.get('source_asset_id') == str(asset.id)} "
                    f"checksum_match={n02.get('checksum') == asset.checksum}"
                )
            n03 = await step("N03", build_transcribe_and_ocr_graph_node)
            if n03:
                print(
                    f"  status={n03.get('status')} language={n03.get('detected_language')} "
                    f"speech_segments={len(n03.get('speech_segments', []))} "
                    f"on_screen_text={len(n03.get('on_screen_text', []))} "
                    f"low_confidence={len(n03.get('low_confidence_spans', []))} "
                    f"visual_observations={len(n03.get('visual_scene_observations', []))} "
                    f"visual_summary={n03.get('visual_evidence_summary')} "
                    f"speech={n03.get('speech_present')} music={n03.get('music_present')} "
                    f"speech_kinds={n03.get('speech_kinds')} "
                    f"lyrics={n03.get('lyrics_present')} "
                    f"box_format={n03.get('ocr_box_format')} "
                    f"prompt={n03.get('prompt_id')}@v{n03.get('prompt_version')}"
                )
                print(f"  warnings={n03.get('warnings')}")

            print(
                "\nN23: using the SOURCE video as a stand-in render (no N21 render exists)."
            )
            state["node_outputs"]["N21"] = {
                "video": {
                    "asset_id": str(asset.id),
                    "checksum": asset.checksum,
                    "mime": "video/mp4",
                    "duration_ms": n02.get("duration_ms"),
                    "width": n02.get("width"),
                    "height": n02.get("height"),
                }
            }
            state["node_outputs"]["N14"] = {
                "status": "stand_in",
                "language_code": "de",
                "headline": "Beach, Please! 2027",
                "voiceover_text": "(stand-in: German copy expected)",
            }
            state["node_outputs"]["N15"] = {
                "status": "stand_in",
                "edit_decision_list": {"note": "stand-in plan"},
            }
            n23 = await step("N23", build_review_render_semantically_graph_node)
            if n23:
                print(
                    f"  status={n23.get('status')} observed_language="
                    f"{n23.get('observed_language')} issue_counts={n23.get('issue_counts')}"
                )
                cats: dict[str, int] = {}
                for issue in n23.get("issues", []):
                    cats[issue["category"]] = cats.get(issue["category"], 0) + 1
                print(f"  categories={cats} advisory_only={n23.get('advisory_only')}")
        print(
            f"\nfake persistence: attempts={len(persistence.attempts)} "
            f"artifacts={len(persistence.artifacts)} (no DB rows written)"
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--campaign-id", type=uuid.UUID)
    parser.add_argument("--short-id", type=uuid.UUID)
    parser.add_argument("--model", help="Override the Gemini media model (live only).")
    args = parser.parse_args()
    if args.dry_run:
        asyncio.run(dry_run())
        return
    if args.campaign_id is None:
        parser.error("--live requires --campaign-id")
    asyncio.run(live(args.campaign_id, args.short_id, args.model))


if __name__ == "__main__":
    main()
