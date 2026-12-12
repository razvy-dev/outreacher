"""Wikipedia REST adapter for the research fetch layer.

Only hosts matching ``https://{lang}.wikipedia.org`` are ever requested; the
language tag is validated against a strict pattern and no arbitrary URLs are
accepted, so no model- or user-supplied URL reaches the network. Redirects are
not followed. Provider failures surface as sanitized ``AppError`` responses
with no response-body details.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

from app.core.exceptions import AppError

ADAPTER_VERSION = "wikipedia-rest-v1"
MAX_RESPONSE_BYTES = 512 * 1024
REQUEST_TIMEOUT_SECONDS = 30.0
_LANGUAGE_PATTERN = re.compile(r"^[a-z]{2,3}$")


def _validate_language_tag(language_tag: str) -> str:
    language_tag = language_tag.strip().lower()
    if not _LANGUAGE_PATTERN.match(language_tag):
        raise AppError(
            422,
            "invalid_language_tag",
            "The language tag must be a 2-3 letter primary subtag.",
        )
    return language_tag


def _request_headers() -> dict[str, str]:
    return {
        "Accept": "application/json",
        "User-Agent": "Outreacher/0.1 (campaign adaptation research)",
    }


def canonicalize_payload(payload: dict[str, Any]) -> tuple[str, str]:
    """Return the canonical JSON text and its SHA-256 hash for a raw payload."""
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class WikipediaSearchHit:
    page_id: int
    key: str
    title: str
    description: str | None


@dataclass(frozen=True)
class WikipediaPageSummary:
    title: str
    key: str
    canonical_url: str
    description: str | None
    extract: str
    timestamp: str | None


class WikipediaClient:
    """Async client for permitted Wikipedia REST endpoints."""

    async def search(
        self, *, language_tag: str, query: str, limit: int
    ) -> list[WikipediaSearchHit]:
        language_tag = _validate_language_tag(language_tag)
        url = f"https://{language_tag}.wikipedia.org/w/rest.php/v1/search/page"
        try:
            async with httpx.AsyncClient(
                timeout=REQUEST_TIMEOUT_SECONDS, follow_redirects=False
            ) as client:
                response = await client.get(
                    url,
                    params={"q": query, "limit": limit},
                    headers=_request_headers(),
                )
        except httpx.HTTPError:
            raise AppError(
                502,
                "source_unavailable",
                "The search source could not be reached.",
            )
        if response.status_code != 200:
            raise AppError(
                502, "source_unavailable", "The search source could not be reached."
            )
        if len(response.content) > MAX_RESPONSE_BYTES:
            raise AppError(
                502, "source_unavailable", "The search response was too large."
            )
        try:
            pages = response.json().get("pages", [])
        except ValueError:
            raise AppError(
                502, "source_unavailable", "The search response was malformed."
            )
        hits: list[WikipediaSearchHit] = []
        for page in pages:
            if not isinstance(page, dict):
                continue
            key = page.get("key")
            title = page.get("title")
            if not isinstance(key, str) or not isinstance(title, str):
                continue
            description = page.get("description")
            hits.append(
                WikipediaSearchHit(
                    page_id=int(page.get("id", 0)),
                    key=key,
                    title=title,
                    description=description if isinstance(description, str) else None,
                )
            )
        return hits

    async def fetch_summary(
        self, *, language_tag: str, key: str
    ) -> tuple[WikipediaPageSummary, dict[str, Any]]:
        language_tag = _validate_language_tag(language_tag)
        if not key or len(key) > 256 or "\n" in key or "\r" in key:
            raise AppError(
                422, "invalid_source_key", "The source key is not a valid page key."
            )
        url = (
            f"https://{language_tag}.wikipedia.org/api/rest_v1/page/summary/"
            f"{quote(key, safe='')}"
        )
        try:
            async with httpx.AsyncClient(
                timeout=REQUEST_TIMEOUT_SECONDS, follow_redirects=False
            ) as client:
                response = await client.get(url, headers=_request_headers())
        except httpx.HTTPError:
            raise AppError(
                502, "source_unavailable", "The source could not be reached."
            )
        if response.status_code == 404:
            raise AppError(404, "source_not_found", "The source page does not exist.")
        if response.status_code != 200:
            raise AppError(
                502, "source_unavailable", "The source could not be reached."
            )
        if len(response.content) > MAX_RESPONSE_BYTES:
            raise AppError(
                502, "source_unavailable", "The source response was too large."
            )
        try:
            payload: dict[str, Any] = response.json()
        except ValueError:
            raise AppError(
                502, "source_unavailable", "The source response was malformed."
            )
        summary = self._parse_summary(language_tag, payload)
        return summary, payload

    @staticmethod
    def _parse_summary(
        language_tag: str, payload: dict[str, Any]
    ) -> WikipediaPageSummary:
        title = payload.get("title")
        extract = payload.get("extract")
        if not isinstance(title, str) or not isinstance(extract, str):
            raise AppError(
                502, "source_unavailable", "The source response was malformed."
            )
        key = (payload.get("titles") or {}).get("canonical")
        if not isinstance(key, str):
            key = title
        description = payload.get("description")
        timestamp = payload.get("timestamp")
        return WikipediaPageSummary(
            title=title,
            key=key,
            canonical_url=f"https://{language_tag}.wikipedia.org/wiki/"
            f"{quote(key, safe='')}",
            description=description if isinstance(description, str) else None,
            extract=extract,
            timestamp=timestamp if isinstance(timestamp, str) else None,
        )
