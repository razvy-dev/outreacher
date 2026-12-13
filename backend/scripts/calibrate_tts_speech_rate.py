"""Measure TTS speaking rate per (provider, language) for the creative timing budget.

Synthesizes a few short ad-style voiceovers per language with exactly the voice
and model N19 (media_render/voiceover_node.py) would use, measures the audio
duration with ffprobe and prints the fitted chars/s and words/s plus the
estimate error of ``creative.timing.estimate_speech_ms`` on held-out texts.
Nothing is persisted; the audio is discarded.

    uv run python scripts/calibrate_tts_speech_rate.py --dry-run
    uv run python scripts/calibrate_tts_speech_rate.py --live --provider elevenlabs

Copy the fitted values into ``SPEECH_RATE`` in creative/timing.py.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import subprocess
import sys
import tempfile
from pathlib import Path

from app.core.config import settings
from app.infrastructure.ai.text_to_audio import SpeechConfig
from app.infrastructure.ai.text_to_audio import build_client as build_tts_client
from app.infrastructure.workflows.campaign_generation.creative.timing import (
    SENTENCE_PAUSE_MS,
    estimate_speech_ms,
    sentences,
    word_count,
)

logger = logging.getLogger("calibrate_tts")

# 4 calibration texts + 1 held-out text per language; ad-style with dates,
# prices and URLs because those dominate real voiceover timing.
SAMPLES: dict[str, dict[str, list[str]]] = {
    "ro": {
        "fit": [
            "Cinci zile de hip-hop la mare. Beach, Please! revine în Costinești, între 7 și 11 iulie 2027.",
            "Biletele sunt deja disponibile. Intră pe beach-please.ro și ia-ți abonamentul de la 189 EUR.",
            "Vara asta, festivalul se mută pe plajă. Artiști mari, nopți lungi și prieteni noi.",
            "Nu rata cel mai mare festival de hip-hop din Europa. Locurile sunt limitate, așa că grăbește-te.",
        ],
        "held_out": [
            "Hip-hop la mare, la NIBIRU. Ia-ți biletul acum pe beach-please.ro, de la 189 EUR.",
        ],
    },
    "bg": {
        "fit": [
            "Пет дни хип-хоп на морето. Beach, Please! се завръща в Костинещ от 7 до 11 юли 2027.",
            "Билетите вече са в продажба. Влез в beach-please.ro и вземи своя пропуск от 189 евро.",
            "Това лято фестивалът се мести на плажа. Големи артисти, дълги нощи и нови приятели.",
            "Не пропускай най-големия хип-хоп фестивал в Европа. Местата са ограничени, побързай.",
        ],
        "held_out": [
            "Хип-хоп на морето, в NIBIRU. Вземи билет сега на beach-please.ro, от 189 евро.",
        ],
    },
    "de": {
        "fit": [
            "Fünf Tage Hip-Hop am Meer. Beach, Please! kehrt vom 7. bis 11. Juli 2027 nach Costinești zurück.",
            "Die Tickets sind ab sofort erhältlich. Geh auf beach-please.ro und sichere dir deinen Pass ab 189 Euro.",
            "Diesen Sommer zieht das Festival an den Strand. Große Künstler, lange Nächte und neue Freunde.",
            "Verpass nicht das größte Hip-Hop-Festival Europas. Die Plätze sind begrenzt, also beeil dich.",
        ],
        "held_out": [
            "Hip-Hop am Meer, im NIBIRU. Hol dir jetzt dein Ticket auf beach-please.ro, ab 189 Euro.",
        ],
    },
    "en": {
        "fit": [
            "Five days of hip-hop by the sea. Beach, Please! returns to Costinești from July 7 to 11, 2027.",
            "Tickets are on sale now. Head to beach-please.ro and grab your pass from 189 EUR.",
            "This summer the festival moves to the beach. Big artists, long nights and new friends.",
            "Don't miss the biggest hip-hop festival in Europe. Spots are limited, so be quick.",
        ],
        "held_out": [
            "Hip-hop by the sea, at NIBIRU. Get your ticket now at beach-please.ro, from 189 EUR.",
        ],
    },
}


def _voice(provider: str, language: str) -> tuple[str, str, str]:
    """(api_key, model, voice) exactly as N19's _provider_setup picks them."""
    if provider == "openai":
        key = settings.OPENAI_API_KEY
        return (
            key.get_secret_value() if key else "",
            settings.OPENAI_TTS_MODEL,
            settings.OPENAI_TTS_VOICE,
        )
    key = settings.ELEVENLABS_API_KEY
    return (
        key.get_secret_value() if key else "",
        settings.ELEVENLABS_TTS_MODEL,
        settings.ELEVENLABS_VOICES.get(language) or settings.ELEVENLABS_VOICE_ID,
    )


def _duration_ms(audio: bytes) -> int:
    with tempfile.NamedTemporaryFile(suffix=".mp3") as handle:
        Path(handle.name).write_bytes(audio)
        out = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                handle.name,
            ],
            capture_output=True,
            check=True,
            text=True,
        )
    return int(round(float(json.loads(out.stdout)["format"]["duration"]) * 1000))


async def _measure(provider: str, language: str, text: str) -> int:
    api_key, model, voice = _voice(provider, language)
    client = build_tts_client(provider, api_key)
    result = await client.synthesize(
        text, config=SpeechConfig(model=model, voice=voice, language_code=language)
    )
    if not result.ok or not result.audio:
        raise RuntimeError(f"{provider}/{language}: {result.error}")
    return _duration_ms(result.audio)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--provider", choices=["elevenlabs", "openai"], required=True)
    parser.add_argument("--languages", default="ro,bg,de,en")
    args = parser.parse_args()
    languages = [code.strip() for code in args.languages.split(",") if code.strip()]

    for language in languages:
        sample = SAMPLES[language]
        _, model, voice = _voice(args.provider, language)
        logger.info("== %s %s model=%s voice=%s", args.provider, language, model, voice)
        if args.dry_run:
            for text in sample["fit"] + sample["held_out"]:
                logger.info(
                    "  %d chars %d words est=%d ms",
                    len(text),
                    word_count(text),
                    estimate_speech_ms(text, language, provider=args.provider),
                )
            continue
        chars = words = speech_ms = 0
        for text in sample["fit"]:
            ms = await _measure(args.provider, language, text)
            pauses = (len(sentences(text)) - 1) * SENTENCE_PAUSE_MS
            chars, words, speech_ms = (
                chars + len(text),
                words + word_count(text),
                speech_ms + ms - pauses,
            )
            logger.info("  fit %4d ms  %3d chars  %s", ms, len(text), text[:60])
        seconds = speech_ms / 1000
        fit_cps, fit_wps = chars / seconds, words / seconds
        logger.info(
            "  FIT %s/%s: chars/s=%.2f words/s=%.2f (n=%d)",
            args.provider,
            language,
            fit_cps,
            fit_wps,
            len(sample["fit"]),
        )
        for text in sample["held_out"]:
            ms = await _measure(args.provider, language, text)
            # Same formula as estimate_speech_ms, with the freshly fitted rates.
            pauses = (len(sentences(text)) - 1) * SENTENCE_PAUSE_MS
            est = round(max(word_count(text) / fit_wps, len(text) / fit_cps) * 1000)
            est += pauses
            current = estimate_speech_ms(text, language, provider=args.provider)
            logger.info(
                "  held-out measured=%d ms fitted-estimate=%d ms (%+.1f%%) "
                "table-estimate=%d ms (%+.1f%%)  %s",
                ms,
                est,
                (est - ms) / ms * 100,
                current,
                (current - ms) / ms * 100,
                text[:60],
            )
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    raise SystemExit(asyncio.run(main()))
