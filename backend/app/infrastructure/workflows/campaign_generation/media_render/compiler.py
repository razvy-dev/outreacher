"""Controlled FFmpeg compiler for the shared declarative EditDecisionList.

Separately named deterministic media service (AGENTS.md): nodes never build
FFmpeg arguments themselves. Guarantees:

- argument arrays via ``asyncio.create_subprocess_exec`` only (never a shell);
- every path is inside a per-job directory created under the caller's work dir;
- user text is written to UTF-8 files read with ``drawtext textfile=`` and
  ``expansion=none`` so no caption can inject filter syntax;
- bounded ``-threads`` / ``-filter_complex_threads`` and a hard timeout that
  kills the process;
- fixed output contract: 1080x1920 H.264 (yuv420p, 30 fps) + AAC 48 kHz stereo,
  ``+faststart``; every segment always has an audio stream so A/V endpoint drift
  can be measured downstream.
"""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import uuid
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import settings
from app.infrastructure.generate_video.probe import probe_media
from app.infrastructure.generate_video.runway_aleph import VideoTextEditor
from app.infrastructure.generate_video.text_plate import TextPlateMaker
from app.infrastructure.generate_video.types import MediaProbe
from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
    EditScene,
)
from app.infrastructure.workflows.campaign_generation.media_render.aleph_budget import (
    AlephCostEstimate,
    estimate_aleph_cost,
)
from app.infrastructure.workflows.campaign_generation.media_render.aleph_text_edit import (
    apply_aleph_text_edits,
)
from app.infrastructure.workflows.campaign_generation.media_render.captions import (
    CANVAS_HEIGHT,
    CANVAS_WIDTH,
    FONT_FILE,
    CaptionCue,
    ordered_scenes,
    scene_duration_ms,
    timeline_problems,
)
from app.infrastructure.workflows.campaign_generation.media_render.font_metrics import (
    load_font_metrics,
)
from app.infrastructure.workflows.campaign_generation.media_render.replacements import (
    ReplacementLayout,
    layout_replacement,
)
from app.infrastructure.workflows.campaign_generation.nodes.compile_video import (
    CompiledVideoMetadata,
)

logger = logging.getLogger(__name__)

COMPILER_VERSION = "edl-ffmpeg-compiler-v2"
SUPPORTED_OPERATIONS = frozenset(
    {"keep", "trim", "reorder", "overlay", "caption", "end_card"}
)
REJECTED_OPERATIONS = frozenset({"mask", "crop"})
OUTPUT_FPS = 30
AUDIO_RATE = 48000
DURATION_TOLERANCE_MS = 150
# Voiceover fitting: speed up at most this much; longer narration is reported, never cut.
VOICEOVER_MAX_TEMPO = 1.15
VOICEOVER_TAIL_MARGIN_MS = 100
# "mix_approved" treatment: the source bed sits at SOURCE_BED_VOLUME (setting
# VOICEOVER_SOURCE_BED_VOLUME, default 0.5) and is sidechain-compressed by the
# narration, landing around 0.15-0.25x under speech. At 0 the bed is dropped.
SOURCE_BED_VOLUME = settings.VOICEOVER_SOURCE_BED_VOLUME
DUCK_THRESHOLD = 0.02
DUCK_RATIO = 10
DUCK_ATTACK_MS = 15
DUCK_RELEASE_MS = 400
DUCKING_DESCRIPTION = (
    f"source audio at {SOURCE_BED_VOLUME}x, sidechain-compressed by the narration "
    f"(ratio {DUCK_RATIO}:1, attack {DUCK_ATTACK_MS} ms, release {DUCK_RELEASE_MS} ms)"
    if SOURCE_BED_VOLUME > 0
    else "source audio dropped under the narration (source bed volume 0)"
)
# Passthrough / audio stream copy only for containers and codecs MP4 can carry.
PASSTHROUGH_VIDEO_CODECS = frozenset({"h264"})
COPYABLE_AUDIO_CODECS = frozenset({"aac"})
_SAFE_PATH = re.compile(r"^[A-Za-z0-9_./-]+$")

EffectiveAudio = Literal["keep", "mute", "voiceover", "mix"]


class MediaCompileError(Exception):
    """Compiler failure with a stable code and a log-safe message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class CompileOptions(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    timeout_s: float = Field(default=600.0, gt=0, le=1800)
    threads: int = Field(default=2, ge=1, le=8)
    crf: int = Field(default=20, ge=14, le=30)
    preset: Literal["ultrafast", "veryfast", "faster", "fast", "medium"] = "veryfast"
    audio_bitrate_k: int = Field(default=160, ge=64, le=320)
    max_output_bytes: int = Field(default=300 * 1024 * 1024, gt=0)


class SceneAudioDecision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    scene_index: int = Field(ge=0)
    requested: str
    effective: EffectiveAudio


class CompiledRender(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    output_path: Path
    metadata: CompiledVideoMetadata
    audio_video_drift_ms: int | None = None
    compiler_version: str = COMPILER_VERSION
    options: CompileOptions
    scene_order: list[int]
    cues_burned: int = Field(ge=0)
    # Minimal-change rendering metadata.
    passthrough: bool = False
    audio_copied: bool = False
    # No-change plan that could not be stream-copied (codec/container): the
    # output is re-encoded and no longer bit-identical to the source (X11).
    reencoded_without_changes: bool = False
    text_replacements: list[dict[str, object]] = Field(default_factory=list)
    # Replacements rewritten in place by the video-to-video editor (Aleph);
    # the rest used the cover-box fallback. Warnings explain every fallback.
    text_edit_warnings: list[str] = Field(default_factory=list)
    text_edit_billed_seconds: int = Field(default=0, ge=0)


def unsupported_scene_problems(edl: EditDecisionList) -> list[str]:
    """Actionable reasons the compiler refuses an EDL (empty list = supported)."""
    problems: list[str] = []
    for index, scene in enumerate(edl.scenes):
        if scene.operation in REJECTED_OPERATIONS:
            problems.append(
                f"scene {index}: operation '{scene.operation}' is not implemented by "
                f"{COMPILER_VERSION}; replace it with keep/trim or remove the scene"
            )
        elif scene.operation not in SUPPORTED_OPERATIONS:
            problems.append(f"scene {index}: unknown operation '{scene.operation}'")
        if scene.audio_action == "unknown":
            problems.append(
                f"scene {index}: audio_action is 'unknown'; set keep or mute explicitly"
            )
    problems.extend(timeline_problems(edl))
    if edl.end_card_asset_id is not None:
        problems.append(
            "end_card_asset_id is set but brand-asset end cards are not implemented; "
            "use an end_card scene over the source range with approved CTA text"
        )
    return problems


class VoiceoverFit(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    voiceover_ms: int
    output_ms: int
    tempo: float
    fitted_ms: int
    fits: bool


def fit_voiceover(voiceover_ms: int, output_ms: int) -> VoiceoverFit:
    """Plan how a narration fits the output: pad when shorter, atempo <=1.15x when longer.

    ``fits`` is False when even the maximum speed-up would cut the narration; the
    caller must report that instead of trimming mid-word.
    """
    target = max(output_ms - VOICEOVER_TAIL_MARGIN_MS, 1)
    tempo = 1.0 if voiceover_ms <= target else voiceover_ms / target
    fits = tempo <= VOICEOVER_MAX_TEMPO
    tempo = round(min(tempo, VOICEOVER_MAX_TEMPO), 4)
    return VoiceoverFit(
        voiceover_ms=voiceover_ms,
        output_ms=output_ms,
        tempo=tempo,
        fitted_ms=round(voiceover_ms / tempo),
        fits=fits and round(voiceover_ms / tempo) <= output_ms,
    )


def decide_scene_audio(
    edl: EditDecisionList, *, voiceover_available: bool
) -> list[SceneAudioDecision]:
    """Map requested audio actions to what the compiler will do.

    Without an approved voiceover, voiceover scenes fall back to the source audio;
    callers must label that fallback explicitly in their payload.

    With a voiceover the default treatment is ``mix_approved``: narration over the
    ducked source audio. ``replace_voiceover`` is narration only, and a muted scene
    keeps no source audio so it carries the narration alone.
    """
    # A plan that only says "keep" never asked for narration: the source audio
    # (often music) stays untouched even if a voiceover happens to exist.
    voiceover_requested = any(
        s.audio_action in {"replace_voiceover", "mix_approved", "mute"}
        for s in edl.scenes
    )
    decisions: list[SceneAudioDecision] = []
    for index, scene in ordered_scenes(edl):
        requested = scene.audio_action
        effective: EffectiveAudio
        if requested == "replace_voiceover" or (
            requested == "mute" and voiceover_available
        ):
            effective = "voiceover" if voiceover_available else "keep"
        elif requested == "mute":
            effective = "mute"
        elif voiceover_available and voiceover_requested:
            effective = "mix"
        else:
            effective = "keep"
        decisions.append(
            SceneAudioDecision(
                scene_index=index, requested=requested, effective=effective
            )
        )
    return decisions


def _covers_full_source(
    ordered: list[tuple[int, EditScene]],
    audio: dict[int, SceneAudioDecision],
    source_duration_ms: int | None,
) -> bool:
    """Scenes are the whole source, contiguous, in order, with source audio kept."""
    if not ordered or source_duration_ms is None:
        return False
    if len({scene.source_asset_id for _, scene in ordered}) != 1:
        return False
    cursor = 0
    for index, scene in ordered:
        decision = audio.get(index)
        if decision is not None and decision.effective != "keep":
            return False
        if scene.operation == "end_card" or scene.source_in_ms != cursor:
            return False
        cursor = scene.source_out_ms
    return abs(cursor - source_duration_ms) <= DURATION_TOLERANCE_MS


def _stream_copy_safe(probe: MediaProbe) -> bool:
    if probe.video is None or probe.video.codec not in PASSTHROUGH_VIDEO_CODECS:
        return False
    if "mp4" not in probe.format_name and "mov" not in probe.format_name:
        return False
    return probe.audio is None or probe.audio.codec in COPYABLE_AUDIO_CODECS


def _seconds(ms: int) -> str:
    return f"{ms / 1000:.3f}"


def _checked(path: Path) -> str:
    text = str(path)
    if not _SAFE_PATH.match(text):
        raise MediaCompileError(
            "unsafe_media_path", "Media path contains unsupported characters."
        )
    return text


class FfmpegEdlCompiler:
    """Executes a validated EDL against one local source file."""

    def __init__(
        self,
        options: CompileOptions | None = None,
        *,
        text_editor: VideoTextEditor | None = None,
        text_plates: TextPlateMaker | None = None,
        text_edit_max_seconds: int = 60,
        text_edit_max_credits: int | None = None,
        budget_policy: Literal["all_or_nothing", "partial"] | None = None,
        source_bed_volume: float | None = None,
    ) -> None:
        self.options = options or CompileOptions()
        self.text_editor = text_editor
        self.text_plates = text_plates
        self.text_edit_max_seconds = text_edit_max_seconds
        # Not passed by older callers: fall back to the app settings.
        self.text_edit_max_credits = (
            text_edit_max_credits
            if text_edit_max_credits is not None
            else settings.RUNWAY_MAX_CREDITS_PER_RENDER
        )
        self.budget_policy = budget_policy or settings.RUNWAY_BUDGET_POLICY
        self.source_bed_volume = (
            source_bed_volume
            if source_bed_volume is not None
            else settings.VOICEOVER_SOURCE_BED_VOLUME
        )

    async def compile(
        self,
        *,
        edl: EditDecisionList,
        source_path: Path,
        cues: list[CaptionCue],
        audio: list[SceneAudioDecision],
        work_dir: Path,
        voiceover_path: Path | None = None,
        replacement_expand: dict[tuple[int, int], float] | None = None,
    ) -> CompiledRender:
        """Render the EDL.

        Text replacements are first erased by ``text_editor`` (Aleph) and
        re-lettered in the source's own typeface by ``text_plates`` when both
        are configured; those that fail keep the cover-box path.
        ``replacement_expand`` maps (scene index, replacement index) to a box
        growth factor; N24 uses it for its single collision-repair recompile.
        Edited clips are cached under ``work_dir`` so a recompile is free.
        """
        problems = unsupported_scene_problems(edl)
        if problems:
            raise MediaCompileError("unsupported_edit_operation", "; ".join(problems))
        ordered = ordered_scenes(edl)
        aleph_dir = work_dir / f"aleph-{uuid.uuid4().hex}"
        aleph_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
        preflight_warnings, skip_aleph = await self._aleph_preflight(
            ordered=ordered, source_path=source_path, work_dir=work_dir
        )
        try:
            aleph = await apply_aleph_text_edits(
                editor=None if skip_aleph else self.text_editor,
                plates=self.text_plates,
                ordered=ordered,
                source_path=source_path,
                job_dir=aleph_dir,
                cache_dir=work_dir / "aleph-cache",
                max_billed_seconds=self.text_edit_max_seconds,
            )
            rendered = await self._compile(
                edl=edl,
                source_path=aleph.edited_source or source_path,
                cues=cues,
                audio=audio,
                work_dir=work_dir,
                voiceover_path=voiceover_path,
                replacement_expand=replacement_expand,
                skip_replacements=aleph.handled,
            )
        finally:
            shutil.rmtree(aleph_dir, ignore_errors=True)
        aleph.warnings[:0] = preflight_warnings
        if not aleph.records and not aleph.warnings:
            return rendered
        out_start: dict[int, int] = {}
        cursor = 0
        for index, scene in ordered:
            out_start[index] = cursor
            cursor += scene_duration_ms(scene)
        scenes = dict(ordered)
        records: list[dict[str, object]] = []
        for record in aleph.records:
            index = int(str(record["scene_index"]))
            scene = scenes[index]
            delta = out_start[index] - scene.source_in_ms
            records.append(
                {
                    **record,
                    "start_ms": int(str(record["start_ms"])) + delta,
                    "end_ms": int(str(record["end_ms"])) + delta,
                }
            )
        return rendered.model_copy(
            update={
                "text_replacements": [*rendered.text_replacements, *records],
                "text_edit_warnings": aleph.warnings,
                "text_edit_billed_seconds": aleph.billed_seconds,
            }
        )

    async def _aleph_preflight(
        self,
        *,
        ordered: list[tuple[int, EditScene]],
        source_path: Path,
        work_dir: Path,
    ) -> tuple[list[str], bool]:
        """Estimate Aleph credits before spending; (warnings, skip Aleph entirely).

        Under ``all_or_nothing`` an over-cap estimate skips Aleph for the whole
        render so the video never mixes Aleph-erased and cover-box captions. A
        failing estimate never fails the render.
        """
        if self.text_editor is None or self.text_plates is None:
            return [], False
        try:
            estimate = await estimate_aleph_cost(
                ordered=ordered,
                source_path=source_path,
                cache_dir=work_dir / "aleph-cache",
                editor_model=self.text_editor.model,
                credits_per_second=settings.RUNWAY_CREDITS_PER_SECOND,
                min_credits=settings.RUNWAY_MIN_CREDITS_PER_TASK,
            )
        except Exception as exc:  # noqa: BLE001 - estimate must never fail a render
            logger.warning("aleph_budget_preflight estimate failed: %s", exc)
            return [
                f"aleph_budget_preflight: estimate failed ({exc}); continuing."
            ], False
        if not estimate.chunks:
            return [], False
        warnings = [self._estimate_summary(estimate)]
        logger.info(warnings[0])
        over_seconds = estimate.uncached_seconds > self.text_edit_max_seconds
        over_credits = (
            self.text_edit_max_credits is not None
            and estimate.uncached_credits > self.text_edit_max_credits
        )
        if self.budget_policy == "all_or_nothing" and (over_seconds or over_credits):
            cap = f"{self.text_edit_max_seconds} s"
            if self.text_edit_max_credits is not None:
                cap += f" / {self.text_edit_max_credits} credits"
            warnings.append(
                f"aleph_budget_preflight: needs {estimate.uncached_seconds} s / "
                f"{estimate.uncached_credits} credits uncached, cap is {cap}; "
                "text edit skipped for the whole render"
            )
            return warnings, True
        return warnings, False

    @staticmethod
    def _estimate_summary(estimate: AlephCostEstimate) -> str:
        return (
            f"aleph_budget_preflight: {len(estimate.chunks)} chunks, "
            f"{estimate.uncached_seconds}/{estimate.total_seconds} s uncached, "
            f"{estimate.uncached_credits} credits "
            f"(worst case {estimate.worst_case_credits}), "
            f"{estimate.cached_share:.0%} cached"
        )

    async def _compile(
        self,
        *,
        edl: EditDecisionList,
        source_path: Path,
        cues: list[CaptionCue],
        audio: list[SceneAudioDecision],
        work_dir: Path,
        voiceover_path: Path | None,
        replacement_expand: dict[tuple[int, int], float] | None,
        skip_replacements: set[tuple[int, int]],
    ) -> CompiledRender:
        problems = unsupported_scene_problems(edl)
        if problems:
            raise MediaCompileError("unsupported_edit_operation", "; ".join(problems))
        if any(d.effective in {"voiceover", "mix"} for d in audio) and (
            voiceover_path is None
        ):
            raise MediaCompileError(
                "voiceover_missing", "A voiceover scene was planned without audio."
            )
        job_dir = work_dir / f"render-{uuid.uuid4().hex}"
        job_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
        output_path = job_dir / "output.mp4"
        source_probe = await probe_media(source_path, timeout_s=30)
        if not source_probe.has_video:
            raise MediaCompileError("source_has_no_video", "Source has no video.")
        decisions = {d.scene_index: d for d in audio}
        ordered = ordered_scenes(edl)
        total_ms = sum(scene_duration_ms(scene) for _, scene in ordered)
        layouts = await self._layout_replacements(
            ordered, source_path, replacement_expand or {}, skip_replacements
        )
        full_source = _covers_full_source(ordered, decisions, source_probe.duration_ms)
        no_changes = (
            not skip_replacements
            and full_source
            and not cues
            and not layouts
            and all(s.operation == "keep" and not s.overlay_text for _, s in ordered)
        )
        if no_changes and _stream_copy_safe(source_probe):
            return await self._passthrough(
                source_path=source_path,
                output_path=output_path,
                source_duration_ms=source_probe.duration_ms or total_ms,
                ordered=ordered,
            )
        if full_source:
            rendered = await self._render_full_source(
                source_path=source_path,
                output_path=output_path,
                job_dir=job_dir,
                total_ms=total_ms,
                cues=cues,
                layouts=layouts,
                ordered=ordered,
                copy_audio=(
                    source_probe.audio is not None
                    and source_probe.audio.codec in COPYABLE_AUDIO_CODECS
                ),
                has_audio=source_probe.has_audio,
            )
            if no_changes:
                rendered = rendered.model_copy(
                    update={"reencoded_without_changes": True}
                )
            return rendered
        if voiceover_path is not None and any(
            d.effective in {"voiceover", "mix"} for d in audio
        ):
            voiceover_path = await self._fit_voiceover(
                voiceover_path, total_ms=total_ms, job_dir=job_dir
            )

        args: list[str] = [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-v",
            "error",
            "-y",
            "-filter_complex_threads",
            str(self.options.threads),
        ]
        filters: list[str] = []
        concat_inputs: list[str] = []
        input_index = 0
        src = _checked(source_path)
        for position, (scene_index, scene) in enumerate(ordered):
            duration = scene_duration_ms(scene)
            dur_s = _seconds(duration)
            args += ["-ss", _seconds(scene.source_in_ms), "-t", dur_s, "-i", src]
            v_in = input_index
            input_index += 1
            filters.append(self._video_chain(v_in, scene, dur_s, f"v{position}"))
            decision = decisions.get(scene_index)
            effective = decision.effective if decision else "keep"
            vo_in: int | None = None
            if effective in {"voiceover", "mix"} and voiceover_path is not None:
                args += [
                    "-ss",
                    _seconds(scene.output_start_ms),
                    "-t",
                    dur_s,
                    "-i",
                    _checked(voiceover_path),
                ]
                vo_in = input_index
                input_index += 1
            filters.append(
                self._audio_chain(
                    effective=effective,
                    source_input=v_in if source_probe.has_audio else None,
                    voiceover_input=vo_in,
                    dur_s=dur_s,
                    label=f"a{position}",
                    source_bed_volume=self.source_bed_volume,
                )
            )
            concat_inputs.append(f"[v{position}][a{position}]")
        filters.append(
            "".join(concat_inputs) + f"concat=n={len(ordered)}:v=1:a=1[vcat][acat]"
        )
        text_filters = self._replacement_filters(layouts, job_dir) + self._text_filters(
            cues, job_dir
        )
        if text_filters:
            filters.append("[vcat]" + ",".join(text_filters) + "[vout]")
        else:
            filters.append("[vcat]null[vout]")
        total_s = _seconds(total_ms)
        filters.append(
            f"[acat]apad=whole_dur={total_s},atrim=duration={total_s},"
            "asetpts=PTS-STARTPTS[aout]"
        )
        args += [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            self.options.preset,
            "-crf",
            str(self.options.crf),
            "-profile:v",
            "high",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(OUTPUT_FPS),
            "-c:a",
            "aac",
            "-b:a",
            f"{self.options.audio_bitrate_k}k",
            "-ar",
            str(AUDIO_RATE),
            "-ac",
            "2",
            "-threads",
            str(self.options.threads),
            "-t",
            total_s,
            "-movflags",
            "+faststart",
            _checked(output_path),
        ]
        await self._run(args)
        return await self._finish(
            output_path=output_path,
            total_ms=total_ms,
            ordered=ordered,
            cues=cues,
            layouts=layouts,
        )

    async def _finish(
        self,
        *,
        output_path: Path,
        total_ms: int,
        ordered: list[tuple[int, EditScene]],
        cues: list[CaptionCue],
        layouts: list[ReplacementLayout],
        passthrough: bool = False,
        audio_copied: bool = False,
    ) -> CompiledRender:
        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise MediaCompileError("render_output_missing", "FFmpeg produced no file.")
        if output_path.stat().st_size > self.options.max_output_bytes:
            raise MediaCompileError(
                "render_output_too_large", "Rendered file exceeds the size limit."
            )
        probe = await probe_media(output_path, timeout_s=30)
        if probe.video is None or probe.duration_ms is None:
            raise MediaCompileError(
                "render_probe_failed", "Output has no video stream."
            )
        # A passthrough is the untouched source, so it keeps the source size.
        if not passthrough and (probe.video.width, probe.video.height) != (
            CANVAS_WIDTH,
            CANVAS_HEIGHT,
        ):
            raise MediaCompileError(
                "render_dimensions_mismatch", "Output is not 1080x1920."
            )
        if abs(probe.duration_ms - total_ms) > DURATION_TOLERANCE_MS:
            raise MediaCompileError(
                "render_duration_mismatch",
                f"Output duration {probe.duration_ms} ms differs from plan {total_ms} ms.",
            )
        video_ms = probe.video.duration_ms or probe.duration_ms
        audio_ms = probe.audio.duration_ms if probe.audio else None
        drift = abs(video_ms - audio_ms) if audio_ms is not None else None
        return CompiledRender(
            output_path=output_path,
            metadata=CompiledVideoMetadata(
                duration_ms=probe.duration_ms,
                width=probe.video.width,
                height=probe.video.height,
                video_codec=probe.video.codec,
                audio_codec=probe.audio.codec if probe.audio else None,
                has_audio=probe.has_audio,
            ),
            audio_video_drift_ms=drift,
            options=self.options,
            scene_order=[index for index, _ in ordered],
            cues_burned=len(cues),
            passthrough=passthrough,
            audio_copied=audio_copied,
            text_replacements=[layout.summary() for layout in layouts],
        )

    async def _passthrough(
        self,
        *,
        source_path: Path,
        output_path: Path,
        source_duration_ms: int,
        ordered: list[tuple[int, EditScene]],
    ) -> CompiledRender:
        """Nothing to change: re-mux the original streams into MP4, no re-encode."""
        args = [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-v",
            "error",
            "-y",
            "-i",
            _checked(source_path),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            "-f",
            "mp4",
            _checked(output_path),
        ]
        await self._run(args)
        return await self._finish(
            output_path=output_path,
            total_ms=source_duration_ms,
            ordered=ordered,
            cues=[],
            layouts=[],
            passthrough=True,
            audio_copied=True,
        )

    async def _render_full_source(
        self,
        *,
        source_path: Path,
        output_path: Path,
        job_dir: Path,
        total_ms: int,
        cues: list[CaptionCue],
        layouts: list[ReplacementLayout],
        ordered: list[tuple[int, EditScene]],
        copy_audio: bool,
        has_audio: bool,
    ) -> CompiledRender:
        """Whole source kept in order: one video re-encode, source audio copied."""
        total_s = _seconds(total_ms)
        video = [
            f"[0:v]fps={OUTPUT_FPS}",
            (
                f"scale={CANVAS_WIDTH}:{CANVAS_HEIGHT}:"
                "force_original_aspect_ratio=decrease:flags=lanczos"
            ),
            f"pad={CANVAS_WIDTH}:{CANVAS_HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black",
            "setsar=1",
            "format=yuv420p",
            "tpad=stop_mode=clone:stop_duration=1",
            f"trim=duration={total_s}",
            "setpts=PTS-STARTPTS",
            *self._replacement_filters(layouts, job_dir),
            *self._text_filters(cues, job_dir),
        ]
        filters = [",".join(video) + "[vout]"]
        audio_args: list[str]
        if has_audio and copy_audio:
            audio_args = ["-map", "0:a:0", "-c:a", "copy"]
        else:
            if has_audio:
                filters.append(
                    f"[0:a]aresample={AUDIO_RATE},"
                    "aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"apad=whole_dur={total_s},atrim=duration={total_s}[aout]"
                )
            else:
                filters.append(
                    f"anullsrc=r={AUDIO_RATE}:cl=stereo,atrim=duration={total_s}[aout]"
                )
            audio_args = [
                "-map",
                "[aout]",
                "-c:a",
                "aac",
                "-b:a",
                f"{self.options.audio_bitrate_k}k",
                "-ar",
                str(AUDIO_RATE),
                "-ac",
                "2",
            ]
        args = [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-v",
            "error",
            "-y",
            "-filter_complex_threads",
            str(self.options.threads),
            "-i",
            _checked(source_path),
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[vout]",
            *audio_args,
            "-c:v",
            "libx264",
            "-preset",
            self.options.preset,
            "-crf",
            str(self.options.crf),
            "-profile:v",
            "high",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(OUTPUT_FPS),
            "-threads",
            str(self.options.threads),
            "-t",
            total_s,
            "-movflags",
            "+faststart",
            _checked(output_path),
        ]
        await self._run(args)
        return await self._finish(
            output_path=output_path,
            total_ms=total_ms,
            ordered=ordered,
            cues=cues,
            layouts=layouts,
            audio_copied=has_audio and copy_audio,
        )

    async def _layout_replacements(
        self,
        ordered: list[tuple[int, EditScene]],
        source_path: Path,
        expand: dict[tuple[int, int], float],
        skip: set[tuple[int, int]] | None = None,
    ) -> list[ReplacementLayout]:
        if not any(scene.text_replacements for _, scene in ordered):
            return []
        metrics = load_font_metrics(FONT_FILE)
        frames: dict[int, bytes | None] = {}
        layouts: list[ReplacementLayout] = []
        output_cursor = 0
        for scene_index, scene in ordered:
            duration = scene_duration_ms(scene)
            for r_index, replacement in enumerate(scene.text_replacements):
                if skip and (scene_index, r_index) in skip:
                    continue
                if replacement.start_ms >= duration:
                    raise MediaCompileError(
                        "text_replacement_out_of_scene",
                        f"scene {scene_index} replacement {r_index} starts after the scene ends",
                    )
                # Sample the fill mid-window: the first frame is often a cut or
                # cross-fade that is unrepresentative of the covered region.
                visible_end = min(replacement.end_ms, duration)
                source_ms = (
                    scene.source_in_ms + (replacement.start_ms + visible_end) // 2
                )
                if source_ms not in frames:
                    frames[source_ms] = await self._canvas_frame(source_path, source_ms)
                try:
                    layouts.append(
                        layout_replacement(
                            replacement,
                            scene_index=scene_index,
                            replacement_index=r_index,
                            scene_output_start_ms=output_cursor,
                            scene_duration_ms=duration,
                            metrics=metrics,
                            frame=frames[source_ms],
                            canvas_w=CANVAS_WIDTH,
                            canvas_h=CANVAS_HEIGHT,
                            expand=expand.get((scene_index, r_index), 1.0),
                        )
                    )
                except ValueError as exc:
                    raise MediaCompileError(
                        "text_replacement_unfittable", str(exc)
                    ) from exc
            output_cursor += duration
        return layouts

    async def _canvas_frame(self, source_path: Path, source_ms: int) -> bytes | None:
        """One source frame scaled/padded exactly like the render, as rgb24."""
        args = [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-v",
            "error",
            "-ss",
            _seconds(source_ms),
            "-i",
            _checked(source_path),
            "-frames:v",
            "1",
            "-vf",
            (
                f"scale={CANVAS_WIDTH}:{CANVAS_HEIGHT}:"
                "force_original_aspect_ratio=decrease:flags=lanczos,"
                f"pad={CANVAS_WIDTH}:{CANVAS_HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black,"
                "format=rgb24"
            ),
            "-f",
            "rawvideo",
            "pipe:1",
        ]
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=30)
        except FileNotFoundError, TimeoutError:
            logger.warning("canvas frame sample failed at %s ms", source_ms)
            return None
        expected = CANVAS_WIDTH * CANVAS_HEIGHT * 3
        return stdout[:expected] if len(stdout) >= expected else None

    @staticmethod
    def _replacement_filters(
        layouts: list[ReplacementLayout], job_dir: Path
    ) -> list[str]:
        """Opaque cover box + fitted localized text per replacement."""
        filters: list[str] = []
        font = _checked(Path(FONT_FILE))
        for n, layout in enumerate(layouts):
            enable = (
                f"enable='gte(t,{_seconds(layout.start_ms)})*"
                f"lt(t,{_seconds(layout.end_ms)})'"
            )
            fill = "0x{:02X}{:02X}{:02X}".format(*layout.fill)
            ink = "0x{:02X}{:02X}{:02X}".format(*layout.text_color)
            filters.append(
                f"drawbox=x={layout.x}:y={layout.y}:w={layout.w}:h={layout.h}:"
                f"color={fill}@1.0:t=fill:{enable}"
            )
            block_h = layout.line_height_px * len(layout.lines)
            top = layout.y + (layout.h - block_h) // 2
            for line_no, line in enumerate(layout.lines):
                text_file = job_dir / f"repl-{n:03d}-{line_no:02d}.txt"
                text_file.write_text(line, encoding="utf-8")
                filters.append(
                    ":".join(
                        [
                            f"drawtext=fontfile={font}",
                            f"textfile={_checked(text_file)}",
                            "expansion=none",
                            f"fontsize={layout.font_px}",
                            f"fontcolor={ink}",
                            f"x={layout.x}+({layout.w}-text_w)/2",
                            f"y={top + line_no * layout.line_height_px}",
                            enable,
                        ]
                    )
                )
        return filters

    async def _fit_voiceover(
        self, voiceover_path: Path, *, total_ms: int, job_dir: Path
    ) -> Path:
        """Loudness-normalise the narration and fit it to the output timeline.

        The result is a stereo 48 kHz WAV exactly ``total_ms`` long, so per-scene
        slices at ``output_start_ms`` stay in sync with the scene timing/captions.
        """
        probe = await probe_media(voiceover_path, timeout_s=30)
        if probe.duration_ms is None:
            raise MediaCompileError(
                "voiceover_unreadable", "Voiceover duration is unknown."
            )
        fit = fit_voiceover(probe.duration_ms, total_ms)
        if not fit.fits:
            raise MediaCompileError(
                "voiceover_too_long",
                f"Voiceover is {probe.duration_ms} ms for a {total_ms} ms video; "
                f"even {VOICEOVER_MAX_TEMPO}x speed-up would cut it. Shorten the script.",
            )
        total_s = _seconds(total_ms)
        chain = ["loudnorm=I=-16:TP=-1.5:LRA=11"]
        if fit.tempo > 1.0:
            chain.append(f"atempo={fit.tempo}")
        chain += [
            f"aresample={AUDIO_RATE}",
            "aformat=sample_fmts=fltp:channel_layouts=stereo",
            f"apad=whole_dur={total_s}",
            f"atrim=duration={total_s}",
            "asetpts=PTS-STARTPTS",
        ]
        fitted = job_dir / "voiceover-fit.wav"
        await self._run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-v",
                "error",
                "-y",
                "-i",
                _checked(voiceover_path),
                "-af",
                ",".join(chain),
                "-ar",
                str(AUDIO_RATE),
                "-ac",
                "2",
                _checked(fitted),
            ]
        )
        return fitted

    @staticmethod
    def _video_chain(input_index: int, scene: EditScene, dur_s: str, label: str) -> str:
        chain = [
            f"[{input_index}:v]trim=duration={dur_s}",
            "setpts=PTS-STARTPTS",
            f"fps={OUTPUT_FPS}",
            (
                f"scale={CANVAS_WIDTH}:{CANVAS_HEIGHT}:"
                "force_original_aspect_ratio=decrease:flags=lanczos"
            ),
            f"pad={CANVAS_WIDTH}:{CANVAS_HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black",
            "setsar=1",
        ]
        if scene.operation == "end_card":
            chain += [
                "gblur=sigma=28",
                "drawbox=x=0:y=0:w=iw:h=ih:color=black@0.55:t=fill",
            ]
        chain += [
            "format=yuv420p",
            "tpad=stop_mode=clone:stop_duration=1",
            f"trim=duration={dur_s}",
            f"setpts=PTS-STARTPTS[{label}]",
        ]
        return ",".join(chain)

    @staticmethod
    def _audio_chain(
        *,
        effective: EffectiveAudio,
        source_input: int | None,
        voiceover_input: int | None,
        dur_s: str,
        label: str,
        source_bed_volume: float = SOURCE_BED_VOLUME,
    ) -> str:
        norm = (
            f"asetpts=PTS-STARTPTS,aresample={AUDIO_RATE},"
            "aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"apad=whole_dur={dur_s},atrim=duration={dur_s}"
        )
        silence = (
            f"anullsrc=r={AUDIO_RATE}:cl=stereo,atrim=duration={dur_s},"
            "aformat=sample_fmts=fltp:channel_layouts=stereo"
        )
        if effective == "voiceover" and voiceover_input is not None:
            return f"[{voiceover_input}:a]atrim=duration={dur_s},{norm}[{label}]"
        if effective == "mix" and voiceover_input is not None:
            voice = f"[{voiceover_input}:a]atrim=duration={dur_s},{norm}"
            if source_input is None or source_bed_volume <= 0:
                return f"{voice}[{label}]"
            # Narration keys a sidechain compressor on the source bed so the source
            # speech/music duck under it and recover in the pauses.
            return (
                f"[{source_input}:a]atrim=duration={dur_s},{norm},"
                f"volume={source_bed_volume}[{label}s];"
                f"{voice},asplit=2[{label}k][{label}v];"
                f"[{label}s][{label}k]sidechaincompress=threshold={DUCK_THRESHOLD}:"
                f"ratio={DUCK_RATIO}:attack={DUCK_ATTACK_MS}:release={DUCK_RELEASE_MS}:"
                f"makeup=1[{label}d];"
                f"[{label}d][{label}v]amix=inputs=2:duration=first:normalize=0,"
                f"alimiter=limit=0.95,atrim=duration={dur_s}[{label}]"
            )
        if effective == "mute" or source_input is None:
            return f"{silence}[{label}]"
        return f"[{source_input}:a]atrim=duration={dur_s},{norm}[{label}]"

    @staticmethod
    def _text_filters(cues: list[CaptionCue], job_dir: Path) -> list[str]:
        filters: list[str] = []
        font = _checked(Path(FONT_FILE))
        for cue in cues:
            box_x = round(cue.box.x * CANVAS_WIDTH)
            box_w = round(cue.box.width * CANVAS_WIDTH)
            box_y = round(cue.box.y * CANVAS_HEIGHT)
            box_h = round(cue.box.height * CANVAS_HEIGHT)
            block_h = cue.line_height_px * len(cue.lines)
            top = box_y + max(0, (box_h - block_h) // 2)
            # Overflowing blocks stay on canvas (bottom-anchored inside 1920 px).
            top = max(0, min(top, CANVAS_HEIGHT - block_h - 8))
            start = _seconds(cue.start_ms)
            end = _seconds(cue.end_ms)
            caption_box = cue.kind != "end_card"
            for line_no, line in enumerate(cue.lines):
                text_file = job_dir / f"cue-{cue.index:03d}-{line_no:02d}.txt"
                text_file.write_text(line, encoding="utf-8")
                y = top + line_no * cue.line_height_px
                parts = [
                    f"drawtext=fontfile={font}",
                    f"textfile={_checked(text_file)}",
                    "expansion=none",
                    f"fontsize={cue.font_size_px}",
                    "fontcolor=white",
                    "borderw=4",
                    "bordercolor=black@0.85",
                    f"x={box_x}+({box_w}-text_w)/2",
                    f"y={y}",
                    f"enable='between(t,{start},{end})'",
                ]
                if caption_box:
                    parts += ["box=1", "boxcolor=black@0.35", "boxborderw=10"]
                filters.append(":".join(parts))
        return filters

    async def _run(self, args: list[str]) -> None:
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise MediaCompileError(
                "ffmpeg_not_found", "FFmpeg is not installed."
            ) from exc
        try:
            _, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=self.options.timeout_s
            )
        except TimeoutError as exc:
            proc.kill()
            await proc.wait()
            raise MediaCompileError(
                "render_timeout", f"FFmpeg exceeded {self.options.timeout_s:.0f}s."
            ) from exc
        if proc.returncode != 0:
            tail = stderr.decode("utf-8", errors="replace").strip()[-400:]
            logger.warning("edl compile failed rc=%s", proc.returncode)
            raise MediaCompileError("render_failed", f"FFmpeg failed: {tail}")
