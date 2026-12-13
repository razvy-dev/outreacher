"""Pure rules deciding whether an email found on a fetched page is a creator's business contact."""

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from app.modules.creator_analogs.materials import fold

EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")

_BAD_TLDS = frozenset({"png", "jpg", "jpeg", "gif", "webp", "svg", "css", "js", "ico"})
_BAD_LOCAL_PARTS = frozenset(
    {
        "noreply",
        "no-reply",
        "donotreply",
        "do-not-reply",
        "privacy",
        "dpo",
        "gdpr",
        "abuse",
        "postmaster",
        "webmaster",
        "hostmaster",
        "legal",
        "unsubscribe",
        "newsletter",
        "example",
        "test",
    }
)
_BAD_DOMAINS = frozenset(
    {
        "example.com",
        "example.org",
        "sentry.io",
        "wixpress.com",
        "domain.com",
        "email.com",
        "yourdomain.com",
    }
)

BUSINESS_KEYWORDS = (
    "booking",
    "bookings",
    "management",
    "manager",
    "mgmt",
    "business",
    "contact",
    "kontakt",
    "contacto",
    "contatti",
    "press",
    "presse",
    "pr",
    "collab",
    "colabor",
    "partnership",
    "parteneriat",
    "sponsor",
    "advertis",
    "commercial",
    "enquir",
    "inquir",
    "agent",
    "agency",
    "impresar",
    "label",
    "office",
)
BUSINESS_LOCAL_PARTS = frozenset(
    {
        "booking",
        "bookings",
        "management",
        "mgmt",
        "manager",
        "contact",
        "business",
        "office",
        "info",
        "press",
        "pr",
        "hello",
        "collab",
        "team",
        "agency",
        "media",
        "partnerships",
    }
)
CONTACT_LINK_KEYWORDS = (
    "contact",
    "kontakt",
    "contacto",
    "contatti",
    "booking",
    "management",
    "impressum",
    "press",
    "business",
    "about",
    "despre",
    "colabor",
    "work-with",
    "partners",
)
# Reference/aggregator hosts are never a creator's own page.
NOT_OWN_HOSTS = (
    "wikipedia.org",
    "wikidata.org",
    "imdb.com",
    "spotify.com",
    "deezer.com",
    "apple.com",
    "last.fm",
    "discogs.com",
    "genius.com",
    "musicbrainz.org",
    "google.com",
)
_NAME_STOPWORDS = frozenset(
    {"the", "and", "von", "van", "der", "del", "los", "las", "band", "feat"}
)
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_LOCAL_SPLIT = re.compile(r"[._+-]+")

Relation = Literal["own_page", "linked_business_page"]


@dataclass(frozen=True)
class ClassifiedEmail:
    email: str
    label: str | None
    via_mailto: bool
    context: str
    anchor_text: str | None


def filter_email(email: str) -> bool:
    """True when the address could be a real contact (not an asset, role or placeholder)."""
    email = email.strip().lower()
    if len(email) > 254 or email.count("@") != 1:
        return False
    local, domain = email.split("@")
    if not local or not domain or "." not in domain:
        return False
    if domain.rsplit(".", 1)[1] in _BAD_TLDS:
        return False
    if local in _BAD_LOCAL_PARTS:
        return False
    return domain not in _BAD_DOMAINS and not domain.endswith(".wixpress.com")


def _matches_keyword(token: str, keyword: str) -> bool:
    return token == keyword or (len(keyword) >= 6 and token.startswith(keyword))


def _keyword_in(text: str) -> str | None:
    tokens = _TOKEN_RE.findall(fold(text))
    for token in tokens:
        for keyword in BUSINESS_KEYWORDS:
            if _matches_keyword(token, keyword):
                return keyword
    return None


def _is_contact_page(page_url: str, page_title: str) -> bool:
    haystack = fold(f"{urlsplit(page_url).path} {page_title}")
    return any(
        word in haystack
        for word in (
            "contact",
            "kontakt",
            "contacto",
            "contatti",
            "booking",
            "impressum",
            "management",
        )
    )


def classify_email(
    email: str,
    context: str,
    anchor_text: str | None,
    page_url: str,
    page_title: str,
    via_mailto: bool,
    relation: Relation,
) -> str | None:
    """Return why the address is business-labelled, or None when it is not."""
    index = fold(context).find(email.lower())
    window = fold(context)
    if index >= 0:
        window = window[max(0, index - 120) : index + len(email) + 120]
    if keyword := _keyword_in(window):
        return keyword
    if anchor_text and (keyword := _keyword_in(anchor_text)):
        return keyword
    local_tokens = [t for t in _LOCAL_SPLIT.split(email.split("@")[0].lower()) if t]
    for token in local_tokens:
        if token in BUSINESS_LOCAL_PARTS:
            return f"local_part:{token}"
    if _is_contact_page(page_url, page_title):
        return "contact_page"
    if via_mailto and relation == "own_page":
        return "mailto_on_own_page"
    return None


def name_tokens(name: str) -> list[str]:
    tokens = [
        t
        for t in _TOKEN_RE.findall(fold(name))
        if len(t) >= 3 and t not in _NAME_STOPWORDS
    ]
    return list(dict.fromkeys(tokens))


def name_in_text(name: str, text: str) -> bool:
    """True when the full folded name, or every name token, occurs in the text."""
    folded_name, folded_text = fold(name), fold(text)
    if not folded_name:
        return False
    if folded_name in folded_text:
        return True
    tokens = name_tokens(name)
    return bool(tokens) and all(t in folded_text for t in tokens)


OwnBasis = Literal["host", "title"]


def page_is_creators_own(name: str, final_url: str, title: str) -> OwnBasis | None:
    """How a page is tied to the creator: 'host', 'title' or None.

    'host': the flattened host contains every name token, or one host label is
    exactly a single name token of 4+ characters (delia.ro). 'title': every name
    token appears in the page title, which is weaker evidence.
    """
    host = (urlsplit(final_url).hostname or "").lower()
    if any(host == h or host.endswith("." + h) for h in NOT_OWN_HOSTS):
        return None
    tokens = name_tokens(name)
    if not tokens:
        return None
    flat_host = re.sub(r"[.\-]", "", fold(host))
    if all(t in flat_host for t in tokens):
        return "host"
    labels = {fold(label).replace("-", "") for label in host.split(".")}
    if any(len(t) >= 4 and t in labels for t in tokens):
        return "host"
    folded_title = fold(title)
    if all(t in folded_title for t in tokens):
        return "title"
    return None


def email_names_creator(name: str, email: str, context: str) -> bool:
    """A name token appears in the address or within 120 chars around it."""
    tokens = name_tokens(name)
    if not tokens:
        return False
    folded_email = fold(email)
    if any(t in folded_email for t in tokens):
        return True
    folded_context = fold(context)
    at = folded_context.find(folded_email)
    if at >= 0:
        folded_context = folded_context[max(0, at - 120) : at + len(folded_email) + 120]
    return any(t in folded_context for t in tokens)


def _rank(item: ClassifiedEmail) -> int:
    label = item.label or ""
    if label in BUSINESS_KEYWORDS:
        return 0
    if label.startswith("local_part:"):
        return 1
    if label == "contact_page":
        return 2
    if label == "mailto_on_own_page":
        return 3
    return 4


def pick_contact(
    items: list[ClassifiedEmail],
) -> tuple[ClassifiedEmail | None, list[str]]:
    """Primary business-labelled email (best label first) and up to 2 other emails."""
    labelled = [i for i in items if i.label is not None]
    if not labelled:
        return None, []
    labelled.sort(key=_rank)
    primary = labelled[0]
    others = [i.email for i in items if i.email != primary.email]
    return primary, list(dict.fromkeys(others))[:2]


def excerpt_around(
    text: str, email: str, anchor_text: str | None = None, radius: int = 150
) -> str:
    """At most 300 chars of page text around the email (mailto-only: anchor + address)."""
    collapsed = " ".join(text.split())
    index = collapsed.lower().find(email.lower())
    if index < 0:
        return f"{(anchor_text or '').strip()} (mailto:{email})".strip()[:300]
    start = max(0, index - radius)
    return collapsed[start : index + len(email) + radius][:300]
