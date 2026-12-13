"""Bounded public web search/extraction with public-address URL validation."""

from __future__ import annotations

import asyncio
import io
import ipaddress
import json
import re
import socket
from dataclasses import dataclass
from html.parser import HTMLParser
from importlib import import_module
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit

import httpx

from app.core.config import settings

MAX_BYTES = 1_000_000
MAX_TEXT = 20_000
TIMEOUT_SECONDS = 12.0
MAX_REDIRECTS = 3
USER_AGENT = "OutreacherResearch/1.0 (+public market research)"
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)")
_HANDLE_RE = re.compile(r"(?<!\w)@[A-Za-z0-9._]{2,30}\b")


class PublicWebError(ValueError):
    """Safe acquisition error code, containing no fetched page text."""


def sanitize_public_text(value: str) -> str:
    """Remove common personal contact details and social handles from excerpts."""
    value = _EMAIL_RE.sub("[email removed]", value)
    value = _PHONE_RE.sub("[phone removed]", value)
    return _HANDLE_RE.sub("[handle removed]", value)


@dataclass(frozen=True)
class PublicPage:
    url: str
    title: str
    publisher: str
    language_tag: str
    content_type: str
    excerpt: str
    payload: dict[str, object]
    published_at: str | None = None


def validate_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme.lower() != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise PublicWebError("invalid_public_url")
    if parsed.port not in (None, 443):
        raise PublicWebError("unsupported_public_port")
    host = parsed.hostname.rstrip(".").lower()
    if (
        not host
        or host == "localhost"
        or host.endswith((".localhost", ".local", ".internal"))
    ):
        raise PublicWebError("private_network_blocked")
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            addresses = [
                ipaddress.ip_address(item[4][0])
                for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            ]
        except OSError:
            raise PublicWebError("dns_lookup_failed") from None
    if not addresses or any(not item.is_global for item in addresses):
        raise PublicWebError("private_network_blocked")
    return urlunsplit(
        ("https", parsed.netloc.lower(), parsed.path or "/", parsed.query, "")
    )


async def validate_url_bounded(value: str) -> str:
    try:
        return await asyncio.wait_for(asyncio.to_thread(validate_url, value), timeout=5)
    except TimeoutError:
        raise PublicWebError("dns_lookup_timeout") from None


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title = ""
        self.language = "und"
        self.published_at: str | None = None
        self._in_title = False
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag.lower() in {
            "script",
            "style",
            "noscript",
            "svg",
            "nav",
            "footer",
            "header",
            "form",
        }:
            self._skip += 1
        if tag.lower() == "title":
            self._in_title = True
        if tag.lower() == "html" and values.get("lang"):
            self.language = values["lang"] or "und"
        if tag.lower() == "meta":
            key = (values.get("property") or values.get("name") or "").lower()
            if key in {"article:published_time", "datepublished", "date"}:
                self.published_at = values.get("content")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {
            "script",
            "style",
            "noscript",
            "svg",
            "nav",
            "footer",
            "header",
            "form",
        }:
            self._skip = max(0, self._skip - 1)
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text:
            return
        if self._in_title:
            self.title += " " + text
        elif not self._skip:
            self.parts.append(text)


def _html_text(value: str) -> tuple[str, str, str]:
    parser = _TextParser()
    parser.feed(value)
    return (
        parser.title.strip()[:512] or "Untitled page",
        parser.language[:8].lower(),
        " ".join(parser.parts)[:MAX_TEXT],
    )


async def _fetch(
    url: str,
    *,
    params: dict[str, str] | None = None,
    _retried_429: bool = False,
) -> tuple[str, str, bytes, int]:
    target = await validate_url_bounded(url)
    if params:
        parsed = urlsplit(target)
        target = urlunsplit(
            (
                parsed.scheme,
                parsed.netloc,
                parsed.path,
                urlencode({**parse_qs(parsed.query), **params}, doseq=True),
                "",
            )
        )
    for hop in range(MAX_REDIRECTS + 1):
        target = await validate_url_bounded(target)
        host = urlsplit(target).hostname
        if host is None:
            raise PublicWebError("invalid_public_url")
        try:
            resolved = await asyncio.wait_for(
                asyncio.to_thread(
                    socket.getaddrinfo, host, 443, type=socket.SOCK_STREAM
                ),
                timeout=5,
            )
        except TimeoutError:
            raise PublicWebError("dns_lookup_timeout") from None
        except OSError:
            raise PublicWebError("dns_lookup_failed") from None
        addresses = sorted({str(ipaddress.ip_address(item[4][0])) for item in resolved})
        if not addresses or any(
            not ipaddress.ip_address(item).is_global for item in addresses
        ):
            raise PublicWebError("private_network_blocked")
        pinned = target.replace(f"https://{host}", f"https://{addresses[0]}", 1)
        async with httpx.AsyncClient(
            timeout=TIMEOUT_SECONDS,
            follow_redirects=False,
            verify=True,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/json,text/plain",
            },
        ) as client:
            try:
                request = client.build_request("GET", pinned)
                request.extensions["sni_hostname"] = host.encode("ascii")
                request.headers["Host"] = host
                response = await client.send(request, stream=True)
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    await response.aclose()
                    if not location or hop >= MAX_REDIRECTS:
                        raise PublicWebError("redirect_limit_exceeded")
                    target = urljoin(target, location)
                    continue
                if response.status_code == 429:
                    retry_value = response.headers.get("retry-after", "0.5")
                    await response.aclose()
                    try:
                        delay = min(3.0, max(0.0, float(retry_value)))
                    except ValueError:
                        delay = 0.5
                    await asyncio.sleep(delay)
                    if not _retried_429:
                        return await _fetch(target, _retried_429=True)
                    raise PublicWebError("rate_limited")
                if not 200 <= response.status_code < 300:
                    status = response.status_code
                    await response.aclose()
                    raise PublicWebError(f"http_status_{status}")
                content_type = (
                    response.headers.get("content-type", "").split(";", 1)[0].lower()
                )
                if content_type not in {
                    "text/html",
                    "application/xhtml+xml",
                    "application/json",
                    "text/plain",
                    "application/pdf",
                }:
                    await response.aclose()
                    raise PublicWebError("unsupported_content_type")
                try:
                    content_length = int(
                        response.headers.get("content-length", "0") or "0"
                    )
                except ValueError:
                    content_length = 0
                if content_length > MAX_BYTES:
                    await response.aclose()
                    raise PublicWebError("response_too_large")
                chunks: list[bytes] = []
                count = 0
                async for chunk in response.aiter_bytes():
                    count += len(chunk)
                    if count > MAX_BYTES:
                        await response.aclose()
                        raise PublicWebError("response_too_large")
                    chunks.append(chunk)
                status = response.status_code
                await response.aclose()
                return target, content_type, b"".join(chunks), status
            except httpx.TimeoutException:
                raise PublicWebError("request_timeout") from None
            except httpx.HTTPError:
                raise PublicWebError("request_failed") from None
    raise PublicWebError("redirect_limit_exceeded")


async def fetch_public_document(url: str) -> tuple[str, str, bytes, int]:
    """Bounded public HTTPS GET (honest User-Agent, SSRF guard, redirect and size limits, no auth, no rendering) for callers that parse the body themselves."""
    return await _fetch(url)


class PublicWebResearchClient:
    async def discover(self, query: str, language: str, limit: int = 5) -> list[str]:
        _url, content_type, body, _ = await _fetch(
            "https://html.duckduckgo.com/html/",
            params={"q": query, "kl": f"{language}-en"},
        )
        if content_type != "text/html":
            raise PublicWebError("search_response_invalid")
        # Search result markup is parsed conservatively; links are independently validated.
        from html.parser import HTMLParser

        class Links(HTMLParser):
            def __init__(self) -> None:
                super().__init__()
                self.links: list[str] = []
                self._div_depth = 0
                self._result_depths: set[int] = set()

            def handle_starttag(
                self, tag: str, attrs: list[tuple[str, str | None]]
            ) -> None:
                values = dict(attrs)
                classes = (values.get("class") or "").split()
                if tag == "div":
                    self._div_depth += 1
                    if "result" in classes:
                        self._result_depths.add(self._div_depth)
                href = values.get("href")
                if (
                    self._result_depths
                    and tag == "a"
                    and "result__a" in classes
                    and href
                ):
                    self.links.append(href)

            def handle_endtag(self, tag: str) -> None:
                if tag == "div" and self._div_depth:
                    self._result_depths.discard(self._div_depth)
                    self._div_depth -= 1

        links = Links()
        links.feed(body.decode("utf-8", errors="replace"))
        candidates: list[str] = []
        seen: set[str] = set()
        candidate_limit = max(limit, min(10, limit * 2))
        for href in links.links[:candidate_limit]:
            candidate = parse_qs(urlsplit(href).query).get("uddg", [href])[0]
            try:
                normalized = await validate_url_bounded(candidate)
            except PublicWebError:
                continue
            if (
                normalized in seen
                or urlsplit(normalized).hostname == "html.duckduckgo.com"
            ):
                continue
            seen.add(normalized)
            candidates.append(normalized)
            if len(candidates) >= limit:
                break
        return candidates

    async def search(
        self, query: str, language: str, limit: int = 5
    ) -> list[PublicPage]:
        pages: list[PublicPage] = []
        for normalized in await self.discover(query, language, limit):
            try:
                pages.append(await self.fetch(normalized))
            except PublicWebError:
                continue
        return pages

    async def fetch(self, url: str) -> PublicPage:
        final_url, content_type, body, status = await _fetch(url)
        if content_type == "application/pdf":
            try:
                pdf_module = import_module("pypdf")
            except ImportError:
                raise PublicWebError("pdf_extractor_unavailable") from None
            try:
                reader = pdf_module.PdfReader(io.BytesIO(body), strict=False)
                pages = reader.pages[:50]
                excerpt = sanitize_public_text(
                    " ".join((page.extract_text() or "") for page in pages)
                )[:MAX_TEXT]
            except Exception:
                raise PublicWebError("pdf_extraction_failed") from None
            if not excerpt.strip():
                raise PublicWebError("pdf_text_unavailable")
            host = urlsplit(final_url).hostname or "Public source"
            return PublicPage(
                final_url,
                host,
                host,
                "und",
                content_type,
                excerpt[:4000],
                {
                    "text": excerpt,
                    "http_status": status,
                    "rendered": False,
                    "pages_read": len(pages),
                },
            )
        text = body.decode("utf-8", errors="replace")
        if content_type in {"text/html", "application/xhtml+xml"}:
            parser = _TextParser()
            parser.feed(text)
            title = sanitize_public_text(parser.title.strip())[:512] or "Untitled page"
            language = parser.language[:8].lower()
            excerpt = sanitize_public_text(" ".join(parser.parts))[:MAX_TEXT]
            published_at = parser.published_at
        elif content_type == "application/json":
            try:
                value = json.loads(text)
            except json.JSONDecodeError:
                raise PublicWebError("invalid_json") from None
            excerpt = sanitize_public_text(json.dumps(value, ensure_ascii=False))[
                :MAX_TEXT
            ]
            title, language = urlsplit(final_url).hostname or "Public source", "und"
            published_at = None
        else:
            excerpt = sanitize_public_text(text)[:MAX_TEXT]
            title, language = urlsplit(final_url).hostname or "Public source", "und"
            published_at = None
        if len(excerpt.strip()) < 200:
            if settings.CAMPAIGN_RESEARCH_BROWSER_ENABLED:
                from app.infrastructure.research.browser_render import (
                    fetch_rendered_page,
                )

                return await fetch_rendered_page(final_url)
            raise PublicWebError("browser_render_disabled")
        if not excerpt.strip():
            raise PublicWebError("empty_page")
        return PublicPage(
            final_url,
            title,
            urlsplit(final_url).hostname or "Unknown",
            language,
            content_type,
            excerpt[:4000],
            {
                "text": excerpt[:MAX_TEXT],
                "http_status": status,
                "rendered": False,
                "published_at": published_at,
            },
            published_at,
        )
