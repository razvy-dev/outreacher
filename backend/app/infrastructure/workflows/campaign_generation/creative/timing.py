"""Shared duration and readability budgets for N14 (voiceover) and N15 (captions).

N14 runs before N15, so both use :func:`planned_output_ms` as the common target
length of the localized Short: N14 writes the voiceover to fit it and N15 is told
to plan an edit of that length (and never shorter than the voiceover).
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass

# Former 15 s target (v1.1 edit planning). Since the minimal-change decision the
# target is the full source length; kept for the legacy planner in edl.py.
DEFAULT_TARGET_OUTPUT_MS = 15_000
MIN_OUTPUT_MS = 8_000
# Ad-read pace (words/s, chars/s incl. spaces) per (TTS provider, language).
# The estimate takes the slower of the two rates, so both must be measured.
# OpenAI (gpt-4o-mini-tts, voice "coral", speed 1.0), measured 2026-12-13:
# ro 133 chars -> 11.7 s, ro 175 chars -> 16.5 s, en 162 chars -> 15.6 s
# (~10.5 chars/s, spoken numbers and URLs included).
# ElevenLabs (eleven_multilingual_v2, default settings) measured 2026-12-13 with
# scripts/calibrate_tts_speech_rate.py: 4 ad-style texts per language, all on
# the default voice JBFqnCBsd6RMkjVDRZzb ("George"; ELEVENLABS_VOICES was empty,
# so these rows are only valid for that voice). Held-out error: ro +1.8%,
# bg -2.2%, de +6.2%, en -16.5% (en under-estimates spoken numbers/URLs; the
# 0.85 fill + N20's 1.15x tempo still absorb it). Log:
# output/pipeline/tts-calibration-elevenlabs.txt.
SPEECH_RATE: dict[tuple[str, str], tuple[float, float]] = {
    ("elevenlabs", "en"): (2.82, 15.3),
    ("elevenlabs", "ro"): (2.42, 14.1),
    ("elevenlabs", "bg"): (2.38, 13.8),
    ("elevenlabs", "de"): (2.33, 14.3),
    ("openai", "en"): (2.6, 10.5),
    ("openai", "ro"): (2.4, 10.5),
    ("openai", "bg"): (2.3, 10.0),
    ("openai", "de"): (2.3, 10.5),
}
DEFAULT_SPEECH_RATE = (2.4, 10.5)
# Pause the TTS inserts at each sentence end after the first.
SENTENCE_PAUSE_MS = 250
# Fill at most this share of the target so N20 never needs the 1.15x speed-up.
VOICEOVER_FILL = 0.85
# N20 fits narration with at most this speed-up (media_render.compiler).
VOICEOVER_MAX_TEMPO = 1.15

# Caption readability (N20 warns above 20 chars/s; we stay well under it).
MAX_CAPTION_CPS = 17.0
MIN_CAPTION_MS = 1_200

# A sentence ends at . ! ? … followed by a word that starts with an uppercase
# letter or digit ("Beach, Please! revine" is one sentence, not two).
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+(?=[\"'„“«(]?[^\W_a-zß-ÿа-яё])")


def planned_output_ms(
    source_duration_ms: int | None,
    *,
    max_duration_ms: int | None = None,
    min_duration_ms: int | None = None,
) -> int | None:
    """Target output length shared by N14 and N15 (None without a source video).

    Minimal-change localization (product decision 2026-12-13): the localized
    Short keeps the full source length; only a verified placement maximum
    shortens it. ``min_duration_ms`` is kept for callers but cannot lengthen the
    source."""
    del min_duration_ms
    if not source_duration_ms or source_duration_ms <= 0:
        return None
    target = source_duration_ms
    if max_duration_ms:
        target = min(target, max_duration_ms)
    return max(1, target)


def active_tts_provider() -> str:
    """The TTS provider N19 will most likely use: the primary when it has a key,
    else the configured fallback (same chain as media_render.voiceover_node)."""
    from app.core.config import settings

    chain = [settings.TTS_PROVIDER]
    if settings.TTS_FALLBACK_PROVIDER and settings.TTS_FALLBACK_PROVIDER not in chain:
        chain.append(settings.TTS_FALLBACK_PROVIDER)
    keys = {
        "elevenlabs": settings.ELEVENLABS_API_KEY,
        "openai": settings.OPENAI_API_KEY,
    }
    for name in chain:
        if keys.get(name):
            return name
    return chain[0]


def speech_rate(
    language_code: str | None, provider: str | None = None
) -> tuple[float, float]:
    base = (language_code or "").lower().split("-")[0]
    name = provider or active_tts_provider()
    return SPEECH_RATE.get((name, base)) or SPEECH_RATE.get(
        ("openai", base), DEFAULT_SPEECH_RATE
    )


def word_count(text: str) -> int:
    return len(re.findall(r"\w[\w'’-]*", text))


def sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_END.split(text.strip()) if part.strip()]


def estimate_speech_ms(
    text: str, language_code: str | None, *, provider: str | None = None
) -> int:
    """Conservative spoken duration: the slower of the word and character rates of
    the TTS provider N19 will use (``provider`` overrides it, for calibration)."""
    text = " ".join(text.split())
    if not text:
        return 0
    wps, cps = speech_rate(language_code, provider)
    seconds = max(word_count(text) / wps, len(text) / cps)
    pauses = max(0, len(sentences(text)) - 1) * SENTENCE_PAUSE_MS
    return int(round(seconds * 1000)) + pauses


@dataclass(frozen=True)
class VoiceoverBudget:
    target_duration_ms: int
    budget_ms: int
    max_words: int
    max_characters: int
    words_per_second: float
    characters_per_second: float
    fill_ratio: float = VOICEOVER_FILL

    def prompt_context(self) -> dict[str, object]:
        return {
            "target_duration_ms": self.target_duration_ms,
            "max_words": self.max_words,
            "max_characters": self.max_characters,
            "rule": (
                "voiceover_text must be speakable at a natural ad pace within "
                f"{self.budget_ms} ms: at most {self.max_words} words and "
                f"{self.max_characters} characters including spaces."
            ),
        }

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def voiceover_budget(target_ms: int, language_code: str | None) -> VoiceoverBudget:
    wps, cps = speech_rate(language_code)
    budget_ms = int(target_ms * VOICEOVER_FILL)
    seconds = budget_ms / 1000
    return VoiceoverBudget(
        target_duration_ms=target_ms,
        budget_ms=budget_ms,
        max_words=max(3, math.floor(seconds * wps)),
        max_characters=max(15, math.floor(seconds * cps)),
        words_per_second=wps,
        characters_per_second=cps,
    )


def cut_to_budget(text: str, budget: VoiceoverBudget, language_code: str | None) -> str:
    """Keep whole sentences that fit; if even the first does not, cut it at a clause
    or word boundary. Never cuts mid-word."""
    kept: list[str] = []
    for sentence in sentences(text):
        candidate = " ".join([*kept, sentence])
        if estimate_speech_ms(candidate, language_code) > budget.budget_ms:
            break
        kept.append(sentence)
    if kept:
        return " ".join(kept)
    first = sentences(text)[0] if sentences(text) else text
    words = first.split()
    while (
        words and estimate_speech_ms(" ".join(words), language_code) > budget.budget_ms
    ):
        words.pop()
    result = " ".join(words).rstrip(",;:–—-")
    return result + "." if result and result[-1] not in ".!?…" else result


def caption_cps(text: str, duration_ms: int) -> float:
    """Reading speed exactly as N20 computes it (media_render.captions)."""
    seconds = duration_ms / 1000
    return round(len(text.strip()) / seconds, 2) if seconds > 0 else math.inf


def caption_fits(text: str, duration_ms: int) -> bool:
    return (
        duration_ms >= MIN_CAPTION_MS
        and caption_cps(text, duration_ms) <= MAX_CAPTION_CPS
    )


def max_caption_chars(duration_ms: int) -> int:
    return math.floor(duration_ms / 1000 * MAX_CAPTION_CPS)
