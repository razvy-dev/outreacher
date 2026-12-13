"""Plain public-page reader used to verify creator business emails.

Unlike ``PublicWebResearchClient.fetch`` (which strips emails and page chrome and
can fall back to browser rendering) this reader keeps header/footer/nav text,
anchors and ``mailto:`` links, because contact details usually live there. It uses
the same honest, non-impersonating transport (``fetch_public_document``): public
HTTPS GET, SSRF guard, no authentication, no script execution, no rendering. It
also honours robots.txt and never decodes obfuscated (Cloudflare) addresses.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from app.infrastructure.research.public_web import (
    PublicWebError,
    fetch_public_document,
)
from app.modules.creator_analogs.constants import (
    MAX_PAGES_PER_HOST,
    is_blocked_host,
)
from app.modules.creator_analogs.email_rules import EMAIL_RE

ROBOTS_AGENT = "OutreacherResearch"
MAX_PAGE_TEXT = 60_000
_SKIP_TAGS = frozenset({"script", "style", "noscript", "svg", "template"})
_HTML_TYPES = frozenset({"text/html", "application/xhtml+xml"})
_WINDOW = 150


class ContactPageError(ValueError):
    """Safe error code only; never carries fetched page text."""


@dataclass(frozen=True)
class PageAnchor:
    href: str
    text: str


@dataclass(frozen=True)
class PageEmail:
    email: str
    context: str
    via_mailto: bool
    anchor_text: str | None


@dataclass(frozen=True)
class ContactPage:
    url: str
    title: str
    text: str
    anchors: list[PageAnchor]
    emails: list[PageEmail]
    obfuscated_email_present: bool
    http_status: int
    content_type: str


@dataclass
class _Anchor:
    href: str
    parts: list[str] = field(default_factory=list)


class _ContactParser(HTMLParser):
    """Visible text including header/footer/nav, anchors and mailto links."""

    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.title_parts: list[str] = []
        self.parts: list[str] = []
        self.anchors: list[PageAnchor] = []
        self.mailtos: dict[str, str] = {}  # email -> anchor text
        self.obfuscated = False
        self._skip = 0
        self._in_title = False
        self._anchor: _Anchor | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        values = {k.lower(): (v or "") for k, v in attrs}
        if "data-cfemail" in values or "/cdn-cgi/l/email-protection" in values.get(
            "href", ""
        ):
            self.obfuscated = True
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "a" and values.get("href"):
            self._anchor = _Anchor(values["href"].strip())

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._in_title = False
        elif tag == "a" and self._anchor is not None:
            self._close_anchor(self._anchor)
            self._anchor = None

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text:
            return
        if self._in_title:
            self.title_parts.append(text)
        elif not self._skip:
            self.parts.append(text)
            if self._anchor is not None:
                self._anchor.parts.append(text)

    def _close_anchor(self, anchor: _Anchor) -> None:
        text = " ".join(anchor.parts)[:200]
        href = anchor.href
        if href.lower().startswith("mailto:"):
            address = unquote(href[7:].split("?", 1)[0]).strip().lower()
            for item in address.split(","):
                if EMAIL_RE.fullmatch(item.strip()):
                    self.mailtos.setdefault(item.strip(), text)
            return
        if href.startswith("#") or href.lower().startswith(("javascript:", "tel:")):
            return
        self.anchors.append(PageAnchor(urljoin(self.base_url, href), text))


def parse_contact_page(
    html: str, url: str, *, status: int = 200, content_type: str = "text/html"
) -> ContactPage:
    parser = _ContactParser(url)
    parser.feed(html)
    text = " ".join(parser.parts)[:MAX_PAGE_TEXT]
    lowered = text.lower()
    emails: dict[str, PageEmail] = {}
    for match in EMAIL_RE.finditer(text):
        email = match.group(0).lower()
        if email in emails:
            continue
        start = max(0, match.start() - _WINDOW)
        emails[email] = PageEmail(
            email=email,
            context=text[start : match.end() + _WINDOW],
            via_mailto=email in parser.mailtos,
            anchor_text=parser.mailtos.get(email),
        )
    for email, anchor_text in parser.mailtos.items():
        if email in emails:
            continue
        index = lowered.find(anchor_text.lower()) if anchor_text else -1
        context = (
            text[max(0, index - _WINDOW) : index + len(anchor_text) + _WINDOW]
            if index >= 0
            else anchor_text
        )
        emails[email] = PageEmail(email, context, True, anchor_text or None)
    return ContactPage(
        url=url,
        title=(" ".join(parser.title_parts))[:512],
        text=text,
        anchors=parser.anchors[:400],
        emails=list(emails.values()),
        obfuscated_email_present=parser.obfuscated,
        http_status=status,
        content_type=content_type,
    )


class ContactPageReader:
    """Per-run reader: robots cache and a small per-host request budget."""

    def __init__(self) -> None:
        self._robots: dict[str, RobotFileParser | None] = {}
        self._host_fetches: dict[str, int] = {}

    async def _robots_allows(self, host: str, url: str) -> bool:
        if host not in self._robots:
            parsed: RobotFileParser | None
            try:
                _, _, body, _ = await fetch_public_document(
                    f"https://{host}/robots.txt"
                )
                parsed = RobotFileParser()
                parsed.parse(body.decode("utf-8", errors="replace").splitlines())
            except PublicWebError:
                parsed = None  # no readable robots.txt: nothing disallows us
            self._robots[host] = parsed
        parser = self._robots[host]
        return parser is None or parser.can_fetch(ROBOTS_AGENT, url)

    async def read(self, url: str) -> ContactPage:
        host = (urlsplit(url).hostname or "").lower()
        if not host:
            raise ContactPageError("invalid_public_url")
        if is_blocked_host(host):
            raise ContactPageError("platform_page_not_publicly_readable")
        if self._host_fetches.get(host, 0) >= MAX_PAGES_PER_HOST:
            raise ContactPageError("host_fetch_limit")
        self._host_fetches[host] = self._host_fetches.get(host, 0) + 1
        if not await self._robots_allows(host, url):
            raise ContactPageError("robots_disallowed")
        try:
            final_url, content_type, body, status = await fetch_public_document(url)
        except PublicWebError as exc:
            raise ContactPageError(str(exc)) from None
        if content_type not in _HTML_TYPES:
            raise ContactPageError("unsupported_content_type")
        if is_blocked_host(urlsplit(final_url).hostname or ""):
            raise ContactPageError("platform_page_not_publicly_readable")
        return parse_contact_page(
            body.decode("utf-8", errors="replace"),
            final_url,
            status=status,
            content_type=content_type,
        )
