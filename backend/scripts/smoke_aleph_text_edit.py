"""Smoke run: in-place text edit (Aleph) + compile on one source and EDL.

    uv run python scripts/smoke_aleph_text_edit.py --source in.mp4 --edl edl.json \
        --out out.mp4 [--live] [--work-dir DIR]

Without ``--live`` a fake editor tints the whole clip magenta: only the
composited text bands should come out tinted, everything else must match the
source. ``--live`` uses the real Runway Aleph editor but only through its cache
in ``<work-dir>/aleph-cache``: a chunk that is not cached fails with
``runway_spend_blocked`` (that replacement falls back to the cover box) so the
smoke never spends credits. Add ``--allow-runway-spend`` to really call Runway.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import shutil
from pathlib import Path

from app.infrastructure.generate_video.runway_aleph import (
    TextEditError,
    VideoTextEditor,
)
from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
)
from app.infrastructure.workflows.campaign_generation.media_render.box_snap import (
    snap_replacements,
)
from app.infrastructure.workflows.campaign_generation.media_render.compiler import (
    FfmpegEdlCompiler,
    decide_scene_audio,
)
from app.infrastructure.workflows.campaign_generation.media_render.render_service import (
    text_editor_from_settings,
    text_plates_from_settings,
)

logger = logging.getLogger("smoke_aleph_text_edit")


class FakeTintEditor:
    model = "fake-tint"

    async def edit(self, *, clip_path: Path, prompt: str, output_path: Path) -> None:
        logger.info("fake edit prompt: %s", prompt)
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-i",
            str(clip_path),
            "-vf",
            "colorchannelmixer=rr=1:gg=0.4:bb=1",
            "-an",
            str(output_path),
        )
        if await proc.wait() != 0:
            raise TextEditError("fake_failed", "fake tint failed")


class CacheOnlyEditor:
    """Same model id as the real editor (cache keys match); never calls Runway."""

    def __init__(self, model: str) -> None:
        self.model = model

    async def edit(self, *, clip_path: Path, prompt: str, output_path: Path) -> None:
        raise TextEditError(
            "runway_spend_blocked",
            "Chunk not in the Aleph cache; rerun with --allow-runway-spend to pay.",
        )


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--edl", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/aleph-smoke"))
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--allow-runway-spend", action="store_true")
    args = parser.parse_args()

    edl = EditDecisionList.model_validate(json.loads(args.edl.read_text()))
    edl, snaps = await snap_replacements(edl, args.source, [])
    for snap in snaps:
        logger.info("snap %s", snap.summary())
    editor: VideoTextEditor | None = (
        text_editor_from_settings() if args.live else FakeTintEditor()
    )
    if args.live and editor is not None and not args.allow_runway_spend:
        editor = CacheOnlyEditor(editor.model)
    plates = text_plates_from_settings()
    if editor is None or plates is None:
        raise SystemExit("RUNWAY_API_KEY/OPENAI_API_KEY missing or text edit disabled")
    compiler = FfmpegEdlCompiler(
        text_editor=editor, text_plates=plates, text_edit_max_seconds=40
    )
    args.work_dir.mkdir(parents=True, exist_ok=True)
    render = await compiler.compile(
        edl=edl,
        source_path=args.source,
        cues=[],
        audio=decide_scene_audio(edl, voiceover_available=False),
        work_dir=args.work_dir,
    )
    shutil.copyfile(render.output_path, args.out)
    shutil.rmtree(render.output_path.parent, ignore_errors=True)
    logger.info(
        "done out=%s duration=%s audio_copied=%s billed_s=%s",
        args.out,
        render.metadata.duration_ms,
        render.audio_copied,
        render.text_edit_billed_seconds,
    )
    for item in render.text_replacements:
        logger.info("replacement %s", json.dumps(item, ensure_ascii=False)[:400])
    for warning in render.text_edit_warnings:
        logger.warning("text edit: %s", warning)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(main())
