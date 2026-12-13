"""N02: inspect a source video and return bounded scene candidates.

This node is intentionally not registered in the shared graph. The caller must
provide an already-authorized local media path; asset resolution and durable
artifact persistence remain outside this media adapter until the node contracts
are integrated.
"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.generate_video.probe import probe_media
from app.infrastructure.generate_video.types import MediaProbe, VideoGenerationError


class SceneCandidate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    representative_frame_ms: int = Field(ge=0)
    score: float = Field(ge=0.0, le=1.0)


class SourceMediaInspection(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    probe: MediaProbe
    scene_candidates: list[SceneCandidate] = Field(default_factory=list, max_length=120)
    warnings: list[str] = Field(default_factory=list, max_length=30)


async def _extract_scene_candidates(
    path: Path,
    *,
    duration_ms: int,
    threshold: float,
    max_scenes: int,
    timeout_s: float,
) -> list[SceneCandidate]:
    if shutil.which("ffmpeg") is None:
        raise VideoGenerationError(
            "ffmpeg executable not found in PATH",
            status_code=503,
            code="ffmpeg_not_found",
        )

    command = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-i",
        str(path),
        "-vf",
        f"select='gt(scene,{threshold})',showinfo",
        "-an",
        "-f",
        "null",
        "-",
    ]
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise VideoGenerationError(
            "ffmpeg executable not found in PATH",
            status_code=503,
            code="ffmpeg_not_found",
        ) from exc

    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout_s)
    except TimeoutError as exc:
        process.kill()
        await process.wait()
        raise VideoGenerationError(
            f"Scene detection timed out after {timeout_s}s",
            status_code=504,
            code="scene_detection_timeout",
        ) from exc

    if process.returncode != 0:
        message = stderr.decode("utf-8", errors="replace")[-1000:].strip()
        raise VideoGenerationError(
            f"Scene detection failed: {message or 'invalid media'}",
            status_code=422,
            code="scene_detection_failed",
        )

    candidates: list[SceneCandidate] = []
    previous_ms = 0
    for line in stderr.decode("utf-8", errors="replace").splitlines():
        if "showinfo" not in line or "pts_time:" not in line:
            continue
        try:
            seconds = float(line.split("pts_time:", maxsplit=1)[1].split()[0])
        except (ValueError, IndexError):
            continue
        timestamp_ms = max(0, min(duration_ms, round(seconds * 1000)))
        if timestamp_ms <= previous_ms or timestamp_ms >= duration_ms:
            continue
        candidates.append(
            SceneCandidate(
                start_ms=previous_ms,
                end_ms=timestamp_ms,
                representative_frame_ms=(previous_ms + timestamp_ms) // 2,
                score=0.5,
            )
        )
        previous_ms = timestamp_ms
        if len(candidates) >= max_scenes - 1:
            break

    if previous_ms < duration_ms:
        candidates.append(
            SceneCandidate(
                start_ms=previous_ms,
                end_ms=duration_ms,
                representative_frame_ms=(previous_ms + duration_ms) // 2,
                score=0.5,
            )
        )
    return candidates[:max_scenes]


async def inspect_source_media(
    media_path: str | Path,
    *,
    scene_threshold: float = 0.35,
    max_scenes: int = 120,
    probe_timeout_s: float = 30.0,
    scene_timeout_s: float = 120.0,
) -> SourceMediaInspection:
    """Probe a local video and find scene-change candidates with FFmpeg.

    Scene scores are placeholders for detector output confidence: FFmpeg's scene
    filter selects boundaries but does not expose a calibrated probability.
    Frame sampling itself is performed by downstream consumers using the
    returned representative timestamps.
    """
    path = Path(media_path)
    probe = await probe_media(path, timeout_s=probe_timeout_s)
    if not probe.has_video:
        raise VideoGenerationError(
            "Source media does not contain a video stream",
            status_code=422,
            code="missing_video_stream",
        )
    if probe.duration_ms is None or probe.duration_ms <= 0:
        raise VideoGenerationError(
            "Source video duration is unavailable",
            status_code=422,
            code="missing_video_duration",
        )

    warnings: list[str] = []
    candidates = await _extract_scene_candidates(
        path,
        duration_ms=probe.duration_ms,
        threshold=scene_threshold,
        max_scenes=max_scenes,
        timeout_s=scene_timeout_s,
    )
    if not probe.has_audio:
        warnings.append("Source video has no audio stream.")
    return SourceMediaInspection(
        probe=probe,
        scene_candidates=candidates,
        warnings=warnings,
    )
