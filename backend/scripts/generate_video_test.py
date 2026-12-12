# ruff: noqa: T201
"""Manual check for generate_video (combines an input video and audio file).

Run from backend/:
    uv run python -m scripts.generate_video_test --video input.mp4 --audio input.mp3
    uv run python -m scripts.generate_video_test --video input.mp4 --audio input.mp3 --out /tmp/out.mp4
    uv run python -m scripts.generate_video_test --video input.mp4 --audio input.mp3 --audio-mode mix --duration-policy match_audio
"""

import argparse
import asyncio
import logging
from pathlib import Path

from app.infrastructure.generate_video import (
    AudioMode,
    DurationPolicy,
    RenderConfig,
    VideoGenerationError,
    generate_video,
)


async def main(
    video: Path,
    audio: Path,
    out: Path,
    audio_mode: AudioMode,
    duration_policy: DurationPolicy,
    source_volume: float,
    voiceover_volume: float,
) -> None:
    config = RenderConfig(
        audio_mode=audio_mode,
        duration_policy=duration_policy,
        source_audio_volume=source_volume,
        voiceover_volume=voiceover_volume,
    )
    try:
        result = await generate_video(video, audio, out, config=config)
    except VideoGenerationError as exc:
        raise SystemExit(f"Error [{exc.code}]: {exc.message}") from exc

    v = result.probe.video
    a = result.probe.audio
    print(f"Output: {result.output_path.resolve()}")
    print(
        f"Elapsed: {result.elapsed_ms} ms | Mode: {result.audio_mode} | Policy: {result.duration_policy}"
    )
    print(
        f"Format: {result.probe.format_name} | Duration: {result.probe.duration_ms} ms | Size: {result.probe.size_bytes} bytes"
    )
    if v is not None:
        print(f"Video: {v.codec} {v.width}x{v.height} @ {v.fps} fps")
    if a is not None:
        print(f"Audio: {a.codec} {a.sample_rate} Hz ({a.channels} ch)")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--video", type=Path, required=True, help="Path to input video file"
    )
    parser.add_argument(
        "--audio", type=Path, required=True, help="Path to input audio file"
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("/tmp/generated_video.mp4"),
        help="Path for rendered MP4 output (default: /tmp/generated_video.mp4)",
    )
    parser.add_argument(
        "--audio-mode",
        choices=["replace", "mix"],
        default="replace",
        help="replace source audio or mix both tracks (default: replace)",
    )
    parser.add_argument(
        "--duration-policy",
        choices=["match_video", "match_audio", "shortest"],
        default="match_video",
        help="how to align differing video/audio durations (default: match_video)",
    )
    parser.add_argument(
        "--source-volume",
        type=float,
        default=0.15,
        help="source audio volume when --audio-mode=mix (default: 0.15)",
    )
    parser.add_argument(
        "--voiceover-volume",
        type=float,
        default=1.0,
        help="input audio volume (default: 1.0)",
    )
    args = parser.parse_args()
    asyncio.run(
        main(
            args.video,
            args.audio,
            args.out,
            args.audio_mode,
            args.duration_policy,
            args.source_volume,
            args.voiceover_volume,
        )
    )
