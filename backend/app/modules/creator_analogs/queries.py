"""Search request builders (pure): structured role fields in, bounded queries out."""

from typing import get_args

from app.infrastructure.research.openai_web_search import WebSearchRequest
from app.modules.creator_analogs.materials import fold
from app.modules.creator_analogs.schemas import (
    CreatorCategory,
    SourceCreatorRolePayload,
)

CATEGORIES: tuple[str, ...] = get_args(CreatorCategory)
MAX_QUERY = 500
_FIELD = 80

_CATEGORY_TERMS: dict[str, tuple[str, ...]] = {
    "singer_musician": ("singer", "musician", "band", "artist", "rapper", "music"),
    "youtuber": ("youtube", "youtuber", "channel", "vlogger", "creator", "subscribers"),
    "other_public_figure": (
        "presenter",
        "host",
        "actor",
        "actress",
        "athlete",
        "comedian",
        "television",
        "tv",
        "celebrity",
        "personality",
        "influencer",
        "chef",
        "model",
        "public figure",
    ),
}

_TEMPLATES: dict[str, tuple[str, str]] = {
    "singer_musician": (
        "Well-known {genre} singers, bands or musicians from {country} popular with "
        "{audience}, comparable in role to {name} ({public_role}, {source_country}). "
        "For each artist cite their official website or official link page and note "
        "charts, awards or local media presence if a page states it.",
        "Official websites of {country} singers and musicians ({genre}) that have a "
        "booking, management or business contact page. Cite that official page for "
        "each artist; give follower or subscriber counts only if a cited page states them.",
    ),
    "youtuber": (
        "Popular YouTubers from {country} making {topic} content for {audience}, "
        "comparable in role to {name}. For each cite their official website or link "
        "page (not only the YouTube channel) and note subscriber counts or local "
        "rankings if a cited page states them.",
        "{country} YouTube creators ({topic}) with an official website or link-in-bio "
        "page that lists a business, collaboration or management contact. Cite that "
        "page for each creator.",
    ),
    "other_public_figure": (
        "Locally famous public figures in {country} (TV presenters, actors, athletes, "
        "comedians, chefs or other personalities) whose public image fits: "
        "{public_role}; {style}; audience {audience}. For each cite their official "
        "website or official management page and evidence of popularity in {country}.",
        "Official websites or management pages of {country} TV presenters, actors, "
        "athletes or other celebrities relevant to {topic} that publish a booking or "
        "business contact. Cite that page for each person.",
    ),
}


def _cut(value: str | None, fallback: str) -> str:
    return " ".join((value or "").split())[:_FIELD] or fallback


def build_profile_request(
    name: str,
    source_country_code: str,
    source_country_name: str,
    language_code: str | None,
) -> WebSearchRequest:
    tokens = sorted(
        (t for t in fold(name).split() if len(t) >= 3), key=len, reverse=True
    )
    terms = (name, tokens[0]) if tokens else (name,)
    return WebSearchRequest(
        area="creator_profile",
        query=(
            f"Who is {name}? Profession, music genre or type of content, "
            "main platform and typical audience."
        )[:MAX_QUERY],
        country_code=source_country_code,
        country_name=source_country_name,
        language_code=language_code,
        category_terms=terms,
        require_current_year=False,
    )


def build_discovery_requests(
    role: SourceCreatorRolePayload,
    country_code: str,
    country_name: str,
    language_code: str | None,
    source_country_name: str,
) -> list[tuple[str, WebSearchRequest]]:
    """Two requests per category (comparable creators; official contact pages)."""
    topic = _cut(role.genre_or_topic, _cut(role.public_role, "their field"))
    fields = {
        "country": country_name,
        "name": _cut(role.creator_name, "the source creator"),
        "public_role": _cut(role.public_role, "public figure"),
        "genre": _cut(role.genre_or_topic, "popular"),
        "topic": topic,
        "audience": _cut(role.audience, "a broad audience"),
        "style": _cut(role.style, "similar style"),
        "source_country": source_country_name,
    }
    topic_terms = tuple(t for t in dict.fromkeys(fold(topic).split()) if len(t) >= 4)[
        :3
    ]
    requests: list[tuple[str, WebSearchRequest]] = []
    for category in CATEGORIES:
        for template in _TEMPLATES[category]:
            requests.append(
                (
                    category,
                    WebSearchRequest(
                        area=f"creator_analogs.{category}",
                        query=template.format(**fields)[:MAX_QUERY],
                        country_code=country_code,
                        country_name=country_name,
                        language_code=language_code,
                        category_terms=_CATEGORY_TERMS[category] + topic_terms,
                        require_current_year=False,
                    ),
                )
            )
    return requests
