# ruff: noqa: T201
"""Manual live check of text_to_audio and audio_to_text (calls ElevenLabs, uses credits).

Run from backend/:
    uv run python -m scripts.audio_roundtrip
    uv run python -m scripts.audio_roundtrip --text "Salut lume" --out /tmp/test.mp3
    uv run python -m scripts.audio_roundtrip --voice <voice_id>
    uv run python -m scripts.audio_roundtrip --mp3 fisier.mp3   # STT only
"""

import argparse
import asyncio
import logging
from pathlib import Path
from typing import Literal

from app.core.config import settings
from app.infrastructure.ai import audio_to_text as stt
from app.infrastructure.ai import text_to_audio as tts

DEFAULT_TEXT = "Salut! Acesta este un test de generare și transcriere audio."


async def main(
    text: str,
    out: Path,
    mp3: Path | None,
    language: str,
    voice: str | None,
    gender: Literal["female", "male"] | None,
) -> None:
    if settings.ELEVENLABS_API_KEY is None:
        raise SystemExit("ELEVENLABS_API_KEY is not set (backend/.env)")
    key = settings.ELEVENLABS_API_KEY.get_secret_value()

    audio: bytes
    if mp3 is not None:
        audio = mp3.read_bytes()
    else:
        speaker = tts.build_client(
            "elevenlabs", key, fallback_voice=settings.ELEVENLABS_VOICE_ID
        )
        speech = await speaker.synthesize(
            text,
            config=tts.SpeechConfig(
                model=settings.ELEVENLABS_TTS_MODEL,
                voice=voice,  # None -> chosen automatically for the language
                language_code=language,
                gender=gender,
            ),
        )
        await speaker.aclose()
        print("TTS ok:", speech.ok, speech.error)
        if not speech.ok:
            return
        out.write_bytes(speech.audio)
        audio = speech.audio
        print(f"mp3: {len(audio)} bytes -> {out}")

    listener = stt.build_client("elevenlabs", key)
    plain = await listener.transcribe(
        audio,
        config=stt.TranscriptionConfig(
            model=settings.ELEVENLABS_STT_MODEL, language=language
        ),
    )
    print("STT ok:", plain.ok, plain.error)
    print("text:", plain.text)

    timed = await listener.transcribe(
        audio,
        config=stt.TranscriptionConfig(
            model=settings.ELEVENLABS_STT_MODEL, language=language, timestamps=True
        ),
    )
    await listener.aclose()
    print(
        "timed ok:",
        timed.ok,
        timed.error,
        "| duration:",
        timed.duration_s,
        "| lang:",
        timed.language,
    )
    for seg in timed.segments:
        print(f"  [{seg.start_s:.2f}-{seg.end_s:.2f}] {seg.text}")
    print(f"  words: {len(timed.words)}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", default=DEFAULT_TEXT)
    parser.add_argument("--out", type=Path, default=Path("/tmp/audio_roundtrip.mp3"))
    parser.add_argument("--mp3", type=Path, help="skip TTS and transcribe this file")
    parser.add_argument("--language", default="ro")
    parser.add_argument("--gender", choices=["female", "male"], default=None)
    parser.add_argument(
        "--voice",
        help="ElevenLabs voice_id (default: chosen automatically for --language)",
    )
    args = parser.parse_args()
    asyncio.run(
        main(args.text, args.out, args.mp3, args.language, args.voice, args.gender)
    )
