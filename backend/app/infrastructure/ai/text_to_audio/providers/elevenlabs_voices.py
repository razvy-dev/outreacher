import asyncio
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Best-first; unknown categories come last.
_CATEGORY_RANK = {"professional": 0, "high_quality": 1, "premade": 2}
_PREFERRED_USE_CASES = frozenset(
    {
        "conversational",
        "narrative_story",
        "social_media",
        "informative_educational",
        "advertisement",
    }
)
_AVOID_USE_CASES = frozenset({"characters_animation", "asmr"})
_AVOID_DESCRIPTIVES = frozenset({"whispery", "raspy", "squeaky", "robotic"})
_MAX_ACCOUNT_PAGES = 5
_MAX_ADD_ATTEMPTS = 3


def _is_native_account_voice(voice: dict[str, Any], language: str) -> bool:
    """True only when the voice's primary language is `language`.

    Premade English voices often list many languages in `verified_languages` but speak
    non-English text with a foreign accent, so we do not match them via `verified_languages`.
    """
    name = str(voice.get("name") or "")
    if name.startswith(f"auto-{language}-"):
        return True
    label_lang = str((voice.get("labels") or {}).get("language") or "").lower()
    if label_lang == language:
        return True
    if str(voice.get("category") or "") == "premade":
        return False
    verified = voice.get("verified_languages") or []
    return any(
        isinstance(v, dict) and str(v.get("language") or "").lower() == language
        for v in verified
    )


def _library_rank(
    voice: dict[str, Any], language: str
) -> tuple[int, int, int, int, int]:
    native_lang = 0 if str(voice.get("language") or "").lower() == language else 1
    use_case = str(voice.get("use_case") or "").lower()
    if use_case in _PREFERRED_USE_CASES:
        use_case_rank = 0
    elif use_case in _AVOID_USE_CASES:
        use_case_rank = 2
    else:
        use_case_rank = 1
    descriptive = str(voice.get("descriptive") or "").lower()
    descriptive_rank = 1 if descriptive in _AVOID_DESCRIPTIVES else 0
    featured_rank = 0 if voice.get("featured") else 1
    usage = int(voice.get("usage_character_count_1y") or 0)
    return (native_lang, use_case_rank, descriptive_rank, featured_rank, -usage)


class VoiceResolver:
    """Picks a voice_id for a language (and optional gender), caching the choice.

    Order: native-language voices already in the account, then the highest-ranked
    natural voice from the public Voice Library (added to the account), else None.
    Raises httpx errors on transport/auth problems so the caller's retry/error mapping applies.
    """

    def __init__(self, http: httpx.AsyncClient):
        self._http = http
        self._cache: dict[tuple[str, str | None], str | None] = {}
        self._lock = asyncio.Lock()

    async def resolve(self, language: str, gender: str | None) -> str | None:
        key = (language, gender)
        async with self._lock:
            if key not in self._cache:
                voice_id = await self._from_account(language, gender)
                if voice_id is None:
                    voice_id = await self._from_library(language, gender)
                self._cache[key] = voice_id
                logger.info(
                    "tts voice chosen language=%s gender=%s voice_id=%s",
                    language,
                    gender,
                    voice_id,
                )
            return self._cache[key]

    async def _from_account(self, language: str, gender: str | None) -> str | None:
        matches: list[dict[str, Any]] = []
        token: str | None = None
        for _ in range(_MAX_ACCOUNT_PAGES):
            params: dict[str, Any] = {"page_size": 100}
            if token:
                params["next_page_token"] = token
            response = await self._http.get("/v2/voices", params=params)
            response.raise_for_status()
            data = response.json()
            for voice in data.get("voices") or []:
                if not _is_native_account_voice(voice, language):
                    continue
                if gender and (voice.get("labels") or {}).get("gender") != gender:
                    continue
                matches.append(voice)
            token = data.get("next_page_token")
            if not data.get("has_more") or not token:
                break
        if not matches:
            return None
        matches.sort(key=lambda v: _CATEGORY_RANK.get(str(v.get("category")), 3))
        picked = matches[0]
        logger.info(
            "tts matched account voice name=%s category=%s voice_id=%s",
            picked.get("name"),
            picked.get("category"),
            picked.get("voice_id"),
        )
        return str(picked["voice_id"])

    async def _fetch_library_candidates(
        self, language: str, gender: str | None, *, category: str | None
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "language": language,
            "sort": "usage_character_count_1y",
            "page_size": 25,
        }
        if category:
            params["category"] = category
        if gender:
            params["gender"] = gender
        response = await self._http.get("/v1/shared-voices", params=params)
        response.raise_for_status()
        voices = response.json().get("voices")
        return list(voices) if isinstance(voices, list) else []

    async def _from_library(self, language: str, gender: str | None) -> str | None:
        candidates = await self._fetch_library_candidates(
            language, gender, category="professional"
        )
        if not candidates:
            candidates = await self._fetch_library_candidates(
                language, gender, category=None
            )
        candidates.sort(key=lambda v: _library_rank(v, language))

        for voice in candidates[:_MAX_ADD_ATTEMPTS]:
            owner, voice_id = voice.get("public_owner_id"), voice.get("voice_id")
            if not owner or not voice_id:
                continue
            try:
                added = await self._http.post(
                    f"/v1/voices/add/{owner}/{voice_id}",
                    json={
                        "new_name": f"auto-{language}-{str(voice.get('name', voice_id))[:40]}"
                    },
                )
                added.raise_for_status()
                added_id = str(added.json().get("voice_id") or voice_id)
                logger.info(
                    "tts added library voice name=%s accent=%s use_case=%s voice_id=%s",
                    voice.get("name"),
                    voice.get("accent"),
                    voice.get("use_case"),
                    added_id,
                )
                return added_id
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code >= 500 or exc.response.status_code in (
                    401,
                    429,
                ):
                    raise
                logger.info(
                    "tts could not add library voice status=%s",
                    exc.response.status_code,
                )
        return None
