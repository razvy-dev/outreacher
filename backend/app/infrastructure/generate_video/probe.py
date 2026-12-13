import asyncio
import json
from pathlib import Path
from typing import Any

from app.infrastructure.generate_video.types import (
    AudioStreamInfo,
    MediaProbe,
    VideoGenerationError,
    VideoStreamInfo,
)


def _parse_duration_ms(raw: Any) -> int | None:
    if raw is None:
        return None
    try:
        seconds = float(raw)
    except (TypeError, ValueError):
        return None
    if seconds < 0:
        return None
    return round(seconds * 1000)


def _parse_int(raw: Any) -> int | None:
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _parse_fps(raw: Any) -> float | None:
    if not isinstance(raw, str) or not raw or raw == "0/0":
        return None
    if "/" in raw:
        num_s, den_s = raw.split("/", maxsplit=1)
        try:
            num = float(num_s)
            den = float(den_s)
        except ValueError:
            return None
        if den <= 0:
            return None
        return round(num / den, 3)
    try:
        return round(float(raw), 3)
    except ValueError:
        return None


async def probe_media(
    path: str | Path,
    *,
    timeout_s: float = 30.0,
) -> MediaProbe:
    """Inspect a media file with ffprobe and return validated stream metadata."""
    media_path = Path(path)
    if not media_path.is_file():
        raise VideoGenerationError(
            f"Media file not found: {media_path}",
            status_code=404,
            code="media_not_found",
        )

    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(media_path),
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise VideoGenerationError(
            "ffprobe executable not found in PATH",
            status_code=503,
            code="ffprobe_not_found",
        ) from exc

    try:
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(),
            timeout=timeout_s,
        )
    except TimeoutError as exc:
        proc.kill()
        await proc.wait()
        raise VideoGenerationError(
            f"ffprobe timed out after {timeout_s}s",
            status_code=504,
            code="ffprobe_timeout",
        ) from exc

    if proc.returncode != 0:
        err_msg = stderr.decode("utf-8", errors="replace").strip()
        raise VideoGenerationError(
            f"ffprobe failed for {media_path.name}: {err_msg or 'invalid media'}",
            status_code=422,
            code="invalid_media",
        )

    try:
        payload: dict[str, Any] = json.loads(stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VideoGenerationError(
            f"ffprobe returned unreadable metadata for {media_path.name}",
            status_code=502,
            code="ffprobe_invalid_output",
        ) from exc

    streams = payload.get("streams") or []
    fmt = payload.get("format") or {}

    video_info: VideoStreamInfo | None = None
    audio_info: AudioStreamInfo | None = None

    for stream in streams:
        codec_type = stream.get("codec_type")
        if codec_type == "video" and video_info is None:
            video_info = VideoStreamInfo(
                codec=str(stream.get("codec_name") or "unknown"),
                width=_parse_int(stream.get("width")) or 0,
                height=_parse_int(stream.get("height")) or 0,
                fps=_parse_fps(
                    stream.get("avg_frame_rate") or stream.get("r_frame_rate")
                ),
                duration_ms=_parse_duration_ms(stream.get("duration")),
            )
        elif codec_type == "audio" and audio_info is None:
            audio_info = AudioStreamInfo(
                codec=str(stream.get("codec_name") or "unknown"),
                sample_rate=_parse_int(stream.get("sample_rate")),
                channels=_parse_int(stream.get("channels")),
                duration_ms=_parse_duration_ms(stream.get("duration")),
            )

    size_bytes = _parse_int(fmt.get("size"))
    if size_bytes is None:
        size_bytes = media_path.stat().st_size

    return MediaProbe(
        format_name=str(fmt.get("format_name") or "unknown"),
        duration_ms=_parse_duration_ms(fmt.get("duration")),
        size_bytes=size_bytes,
        has_video=video_info is not None,
        has_audio=audio_info is not None,
        video=video_info,
        audio=audio_info,
    )
