"""OpenAI Responses API web-search research adapter.

Only cited sources count: every returned record is a ``url_citation``
annotation the provider attached to its answer, with the answer passage that
carries the citation as the excerpt. Model statements without a URL are
dropped. The adapter performs no database writes; the research service
persists the returned records before any workflow node consumes them.

Guards for failure modes observed in a live probe:

* off-category results: a cited passage must mention at least one category
  term supplied by the caller (for example "hip-hop", "festival");
* stale facts: for price/market areas, passages whose newest year is older
  than the current year are dropped;
* stale currency claims: the instructions require the search to verify the
  currency in force on the retrieval date, and every passage keeps its own
  date; the retrieval date is prefixed to the excerpt.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from openai import AsyncOpenAI

from app.core.config import settings
from app.core.exceptions import AppError

ADAPTER_VERSION = "openai-web-search-v1"
PROVIDER = "openai"
REQUEST_TIMEOUT_SECONDS = 45.0
MAX_CONCURRENT_CALLS = 3
MAX_CALLS_PER_RUN = 6
MAX_SOURCES_PER_CALL = 6
MAX_EXCERPT_CHARS = 900
MAX_QUERY_CHARS = 500

_TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "mc_", "_hs", "ref_src", "igshid")
_TRACKING_KEYS = {"ref", "source", "spm", "yclid", "msclkid"}
_YEAR = re.compile(r"\b(20\d{2})\b")
_MARKDOWN_LINK = re.compile(r"\(?\[([^\]]*)\]\((https?://[^)]+)\)\)?")


@dataclass(frozen=True)
class WebSearchRequest:
    """One bounded research question scoped to one country."""

    area: str
    query: str
    country_code: str
    country_name: str
    language_code: str | None
    category_terms: tuple[str, ...]
    require_current_year: bool


@dataclass(frozen=True)
class WebCitation:
    url: str
    title: str
    publisher: str
    excerpt: str
    content_hash: str
    years: tuple[int, ...]


@dataclass(frozen=True)
class WebSearchResult:
    request: WebSearchRequest
    citations: list[WebCitation]
    dropped: dict[str, int]
    retrieved_at: datetime
    model: str
    input_tokens: int
    output_tokens: int
    elapsed_ms: int
    raw_answer_hash: str


def canonical_url(url: str) -> str | None:
    """HTTPS URL with tracking parameters and fragments removed."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme.lower() != "https" or not parts.hostname:
        return None
    if parts.username or parts.password or any(ord(char) < 32 for char in url):
        return None
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith(_TRACKING_PREFIXES)
        and key.lower() not in _TRACKING_KEYS
    ]
    path = parts.path or "/"
    return urlunsplit(("https", parts.netloc.lower(), path, urlencode(query), ""))[
        :2048
    ]


def _instructions(request: WebSearchRequest, today: str) -> str:
    terms = ", ".join(request.category_terms) or "the product category"
    return (
        f"Today is {today}. Research the question for {request.country_name} "
        f"({request.country_code}) only, using web search. Report 3-6 short findings, "
        "one per paragraph. Every finding must end with a citation to the web page "
        "it came from; do not state anything you cannot cite. Start each finding "
        "with the date the fact refers to or was published (for example "
        "'(2026-05)'). Only include items that genuinely belong to this category: "
        f"{terms}. Exclude events or products of other genres even if a page "
        "labels them loosely. Prefer facts from the current year; mark older facts "
        "with their year. If the question involves prices or currency, verify with "
        f"the search which currency is legally in force in {request.country_name} "
        f"on {today} (currencies change, e.g. euro adoptions) and state that with "
        "its effective date and citation; keep prices in the currency they are "
        "actually sold in and give an exchange rate only with its date and citation."
    )


def _paragraph_bounds(text: str, index: int) -> tuple[int, int]:
    start = text.rfind("\n", 0, max(index, 0))
    end = text.find("\n", index)
    return (0 if start < 0 else start + 1, len(text) if end < 0 else end)


def _clean_excerpt(value: str) -> str:
    value = _MARKDOWN_LINK.sub(lambda match: match.group(1), value)
    value = re.sub(r"\s+", " ", value).strip(" -*•\t")
    return value[:MAX_EXCERPT_CHARS]


def _is_relevant(excerpt: str, terms: tuple[str, ...]) -> bool:
    if not terms:
        return True
    lowered = excerpt.lower()
    return any(term.lower() in lowered for term in terms)


def _extract_citations(
    response: Any, request: WebSearchRequest, current_year: int, retrieved: str
) -> tuple[list[WebCitation], dict[str, int], str]:
    dropped: dict[str, int] = {}
    by_url: dict[str, WebCitation] = {}
    answer_parts: list[str] = []

    def drop(reason: str) -> None:
        dropped[reason] = dropped.get(reason, 0) + 1

    for item in getattr(response, "output", None) or []:
        if getattr(item, "type", None) != "message":
            continue
        for content in getattr(item, "content", None) or []:
            text = getattr(content, "text", None)
            if not isinstance(text, str):
                continue
            answer_parts.append(text)
            for annotation in getattr(content, "annotations", None) or []:
                if getattr(annotation, "type", None) != "url_citation":
                    continue
                url = canonical_url(str(getattr(annotation, "url", "") or ""))
                if url is None:
                    drop("non_https_or_invalid_url")
                    continue
                start, end = _paragraph_bounds(
                    text, int(getattr(annotation, "start_index", 0) or 0)
                )
                excerpt = _clean_excerpt(text[start:end])
                if len(excerpt) < 20:
                    drop("empty_excerpt")
                    continue
                if not _is_relevant(excerpt, request.category_terms):
                    drop("off_category")
                    continue
                years = tuple(sorted({int(year) for year in _YEAR.findall(excerpt)}))
                if request.require_current_year and (
                    not years or max(years) < current_year
                ):
                    drop("stale_or_undated")
                    continue
                if url in by_url:
                    continue
                if len(by_url) >= MAX_SOURCES_PER_CALL:
                    drop("over_source_cap")
                    continue
                dated = f"[retrieved {retrieved}; {request.country_code}] {excerpt}"
                digest = hashlib.sha256(
                    json.dumps({"url": url, "excerpt": dated}, sort_keys=True).encode()
                ).hexdigest()
                title = str(getattr(annotation, "title", "") or "").strip()
                by_url[url] = WebCitation(
                    url=url,
                    title=(title or urlsplit(url).hostname or url)[:512],
                    publisher=(urlsplit(url).hostname or "web")[:255],
                    excerpt=dated[:MAX_EXCERPT_CHARS],
                    content_hash=digest,
                    years=years,
                )
    answer_hash = hashlib.sha256("\n".join(answer_parts).encode()).hexdigest()
    return list(by_url.values()), dropped, answer_hash


class OpenAIWebSearchClient:
    """Bounded web-search research calls against the OpenAI Responses API."""

    def __init__(
        self,
        *,
        model: str | None = None,
        max_calls: int = MAX_CALLS_PER_RUN,
        timeout_s: float = REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        key = settings.OPENAI_API_KEY
        if key is None or not key.get_secret_value():
            raise AppError(
                503,
                "web_search_not_configured",
                "The web-search research provider is not configured.",
            )
        self.model = model or settings.AI_MODEL
        self.max_calls = max_calls
        self.timeout_s = timeout_s
        self._client = AsyncOpenAI(
            api_key=key.get_secret_value(), timeout=timeout_s, max_retries=0
        )
        self._slots = asyncio.Semaphore(MAX_CONCURRENT_CALLS)

    async def _one(self, request: WebSearchRequest) -> WebSearchResult:
        async with self._slots:
            now = datetime.now(UTC)
            today = now.date().isoformat()
            started = asyncio.get_running_loop().time()
            tool: dict[str, Any] = {
                "type": "web_search",
                "user_location": {
                    "type": "approximate",
                    "country": request.country_code,
                },
            }
            try:
                response = await asyncio.wait_for(
                    self._client.responses.create(
                        model=self.model,
                        tools=[tool],  # type: ignore[list-item]
                        instructions=_instructions(request, today),
                        input=request.query[:MAX_QUERY_CHARS],
                    ),
                    timeout=self.timeout_s,
                )
            except TimeoutError as exc:
                raise AppError(
                    504, "web_search_timeout", "The web-search provider timed out."
                ) from exc
            except AppError:
                raise
            except Exception as exc:
                raise AppError(
                    502,
                    "web_search_provider_error",
                    "The web-search provider request failed.",
                ) from exc
            citations, dropped, answer_hash = _extract_citations(
                response, request, now.year, today
            )
            usage = getattr(response, "usage", None)
            return WebSearchResult(
                request=request,
                citations=citations,
                dropped=dropped,
                retrieved_at=now,
                model=str(getattr(response, "model", self.model)),
                input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
                output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
                elapsed_ms=int((asyncio.get_running_loop().time() - started) * 1000),
                raw_answer_hash=answer_hash,
            )

    async def search_many(
        self, requests: list[WebSearchRequest]
    ) -> list[WebSearchResult | AppError]:
        """Run at most ``max_calls`` searches concurrently; errors are returned."""
        bounded = requests[: self.max_calls]
        results = await asyncio.gather(
            *(self._one(item) for item in bounded), return_exceptions=True
        )
        output: list[WebSearchResult | AppError] = []
        for result in results:
            if isinstance(result, WebSearchResult | AppError):
                output.append(result)
            else:
                output.append(
                    AppError(
                        502,
                        "web_search_provider_error",
                        "The web-search provider request failed.",
                    )
                )
        return output
