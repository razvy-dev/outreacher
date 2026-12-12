import asyncio
import logging
import shutil
import tempfile
import time
from pathlib import Path

from app.infrastructure.generate_video.probe import probe_media
from app.infrastructure.generate_video.types import (
    MediaProbe,
    RenderConfig,
    RenderResult,
    VideoGenerationError,
)

logger = logging.getLogger(__name__)


def _effective_duration_ms(probe: MediaProbe, *, stream: str) -> int | None:
    if stream == "video" and probe.video and probe.video.duration_ms is not None:
        return probe.video.duration_ms
    if stream == "audio" and probe.audio and probe.audio.duration_ms is not None:
        return probe.audio.duration_ms
    return probe.duration_ms


def _build_ffmpeg_command(
    *,
    video_path: Path,
    audio_path: Path,
    temp_output_path: Path,
    video_probe: MediaProbe,
    audio_probe: MediaProbe,
    config: RenderConfig,
) -> list[str]:
    video_ms = _effective_duration_ms(video_probe, stream="video")
    audio_ms = _effective_duration_ms(audio_probe, stream="audio")

    filter_parts: list[str] = []
    video_map = "0:v:0"

    if (
        config.duration_policy == "match_audio"
        and video_ms is not None
        and audio_ms is not None
        and audio_ms > video_ms
    ):
        pad_s = (audio_ms - video_ms) / 1000.0
        filter_parts.append(
            f"[0:v:0]tpad=stop_mode=clone:stop_duration={pad_s:.3f}[vout]"
        )
        video_map = "[vout]"

    need_apad = (
        config.duration_policy == "match_video"
        and video_ms is not None
        and audio_ms is not None
        and audio_ms < video_ms
    )

    if config.audio_mode == "mix" and video_probe.has_audio:
        src_vol = f"{config.source_audio_volume:.3f}"
        vo_vol = f"{config.voiceover_volume:.3f}"
        vo_chain = f"[1:a:0]volume={vo_vol}"
        if need_apad:
            vo_chain += ",apad"
        vo_chain += "[voa]"
        filter_parts.append(f"[0:a:0]volume={src_vol}[srca]")
        filter_parts.append(vo_chain)
        filter_parts.append(
            "[srca][voa]amix=inputs=2:duration=longest:dropout_transition=0[aout]"
        )
    else:
        vo_chain = f"[1:a:0]volume={config.voiceover_volume:.3f}"
        if need_apad:
            vo_chain += ",apad"
        vo_chain += "[aout]"
        filter_parts.append(vo_chain)

    cmd: list[str] = [
        "ffmpeg",
        "-y",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-i",
        str(audio_path),
        "-filter_complex",
        ";".join(filter_parts),
        "-map",
        video_map,
        "-map",
        "[aout]",
        "-c:v",
        config.video_codec,
        "-preset",
        config.preset,
        "-crf",
        str(config.crf),
        "-pix_fmt",
        config.pixel_format,
        "-c:a",
        config.audio_codec,
        "-b:a",
        config.audio_bitrate,
    ]

    if config.duration_policy == "shortest":
        cmd.append("-shortest")
    elif config.duration_policy == "match_video" and video_ms is not None:
        cmd.extend(["-t", f"{video_ms / 1000.0:.3f}"])
    elif config.duration_policy == "match_audio" and audio_ms is not None:
        cmd.extend(["-t", f"{audio_ms / 1000.0:.3f}"])
    else:
        cmd.append("-shortest")

    if config.faststart:
        cmd.extend(["-movflags", "+faststart"])

    cmd.append(str(temp_output_path))
    return cmd


async def generate_video(
    video_path: str | Path,
    audio_path: str | Path,
    output_path: str | Path,
    *,
    config: RenderConfig | None = None,
) -> RenderResult:
    """Combine an input video and audio file into a rendered MP4 output."""
    cfg = config or RenderConfig()
    src_video = Path(video_path)
    src_audio = Path(audio_path)
    dst_output = Path(output_path)

    video_probe, audio_probe = await asyncio.gather(
        probe_media(src_video, timeout_s=min(30.0, cfg.timeout_s)),
        probe_media(src_audio, timeout_s=min(30.0, cfg.timeout_s)),
    )

    if not video_probe.has_video:
        raise VideoGenerationError(
            f"Input file has no video stream: {src_video.name}",
            status_code=422,
            code="missing_video_stream",
        )
    if not audio_probe.has_audio:
        raise VideoGenerationError(
            f"Input file has no audio stream: {src_audio.name}",
            status_code=422,
            code="missing_audio_stream",
        )

    dst_output.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    with tempfile.TemporaryDirectory(prefix="outreacher_render_") as tmp_dir:
        tmp_output = Path(tmp_dir) / f"render{dst_output.suffix or '.mp4'}"
        cmd = _build_ffmpeg_command(
            video_path=src_video,
            audio_path=src_audio,
            temp_output_path=tmp_output,
            video_probe=video_probe,
            audio_probe=audio_probe,
            config=cfg,
        )

        logger.debug("Running FFmpeg render into %s", tmp_output.name)
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise VideoGenerationError(
                "ffmpeg executable not found in PATH",
                status_code=503,
                code="ffmpeg_not_found",
            ) from exc

        try:
            _, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=cfg.timeout_s,
            )
        except TimeoutError as exc:
            proc.kill()
            await proc.wait()
            raise VideoGenerationError(
                f"FFmpeg render timed out after {cfg.timeout_s}s",
                status_code=504,
                code="ffmpeg_timeout",
            ) from exc

        if proc.returncode != 0 or not tmp_output.is_file():
            err_msg = stderr.decode("utf-8", errors="replace").strip()
            raise VideoGenerationError(
                f"FFmpeg render failed: {err_msg or 'unknown error'}",
                status_code=502,
                code="ffmpeg_render_failed",
            )

        out_probe = await probe_media(tmp_output, timeout_s=min(30.0, cfg.timeout_s))
        if not out_probe.has_video or not out_probe.has_audio:
            raise VideoGenerationError(
                "Rendered output is missing expected video or audio stream",
                status_code=502,
                code="invalid_rendered_output",
            )

        shutil.move(str(tmp_output), str(dst_output))

    elapsed_ms = round((time.monotonic() - started) * 1000)
    return RenderResult(
        output_path=dst_output,
        probe=out_probe,
        audio_mode=cfg.audio_mode,
        duration_policy=cfg.duration_policy,
        elapsed_ms=elapsed_ms,
    )


async def generate_video_bytes(
    video_bytes: bytes,
    audio_bytes: bytes,
    *,
    video_ext: str = ".mp4",
    audio_ext: str = ".mp3",
    config: RenderConfig | None = None,
) -> tuple[bytes, MediaProbe]:
    """Render an MP4 video from in-memory video and audio bytes."""
    if not video_bytes:
        raise VideoGenerationError(
            "Input video bytes are empty",
            status_code=422,
            code="empty_video_input",
        )
    if not audio_bytes:
        raise VideoGenerationError(
            "Input audio bytes are empty",
            status_code=422,
            code="empty_audio_input",
        )

    v_ext = video_ext if video_ext.startswith(".") else f".{video_ext}"
    a_ext = audio_ext if audio_ext.startswith(".") else f".{audio_ext}"

    with tempfile.TemporaryDirectory(prefix="outreacher_render_bytes_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        in_video = tmp_path / f"input_video{v_ext}"
        in_audio = tmp_path / f"input_audio{a_ext}"
        out_video = tmp_path / "output.mp4"
        in_video.write_bytes(video_bytes)
        in_audio.write_bytes(audio_bytes)

        result = await generate_video(
            in_video,
            in_audio,
            out_video,
            config=config,
        )
        return out_video.read_bytes(), result.probe
