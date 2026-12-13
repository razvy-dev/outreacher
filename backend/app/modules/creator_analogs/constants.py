"""Node ids, schema versions, limits and fixed copy for the creator analogs feature."""

from typing import Final

NODE_SOURCE_ROLE: Final = "CA01"
NODE_CANDIDATES: Final = "CA02"
NODE_OUTREACH: Final = "CA03"

SCHEMA_ROLE: Final = "ca01.v1"
SCHEMA_CANDIDATES: Final = "ca02.v1"
SCHEMA_OUTREACH: Final = "ca03.v1"

SERVICE_VERSION: Final = "creator-analogs-v1"
ROLE_GATE: Final = "creator_role"

# Any verified, contactable candidate is shown; the empty result is explicit.
MIN_CONTACTABLE: Final = 1
MAX_SEARCH_CALLS: Final = 6
MAX_CANDIDATES_VERIFIED: Final = 15
MAX_PAGES_PER_CANDIDATE: Final = 3  # own page + 2 linked contact pages
MAX_PAGES_PER_HOST: Final = 3
FETCH_CONCURRENCY: Final = 4
VERIFY_DEADLINE_SECONDS: Final = 180
JOB_STALE_SECONDS: Final = 900
MAX_DISCOVERY_ATTEMPTS_PER_RUN: Final = 5
MAX_ROLE_PROPOSALS_PER_RUN: Final = 5
MAX_DRAFT_JOBS_PER_RUN: Final = 10
MAX_DRAFT_CANDIDATES: Final = 6
MAX_DRAFT_VERSIONS: Final = 10

CATEGORY_LABELS: Final[dict[str, str]] = {
    "singer_musician": "Singers & musicians",
    "youtuber": "YouTubers",
    "other_public_figure": "Other locally famous people",
}

PROMPT_PROPOSE_ROLE: Final = (
    "campaign_generation.creators.propose_source_creator_role",
    "1.0",
)
PROMPT_EXTRACT_CANDIDATES: Final = (
    "campaign_generation.creators.extract_creator_candidates",
    "1.0",
)
PROMPT_DRAFT_OUTREACH: Final = (
    "campaign_generation.creators.draft_creator_outreach",
    "1.0",
)

# Login, script-rendered or captcha-gated platforms: never fetched.
BLOCKED_PLATFORM_HOSTS: Final = (
    "instagram.com",
    "tiktok.com",
    "facebook.com",
    "fb.com",
    "x.com",
    "twitter.com",
    "youtube.com",
    "youtu.be",
    "linkedin.com",
    "threads.net",
    "snapchat.com",
)

ANALOGY_DISCLAIMER: Final = (
    "These are possible local analogs based on public evidence, "
    "not perfect equivalents of the source creator."
)
REVIEW_NOTE: Final = (
    "Drafts are for human review. Outreacher never sends emails or direct messages."
)

ACCESS_LIMITATIONS_BASE: Final[list[str]] = [
    "Search uses the OpenAI web-search provider: cited passages are provider "
    "summaries (not page text), at most 6 sources per call and 6 calls per search.",
    "Instagram, TikTok, Facebook, X, YouTube and LinkedIn pages are not read "
    "(login, script rendering or captcha); the existing creator lookup uses "
    "browser TLS impersonation and is not used here.",
    "An email counts only when it appears verbatim on a page fetched with a plain "
    "public HTTPS GET.",
    "Obfuscated emails are not decoded.",
    "Ownership of a website cannot be proven beyond the creator name in the host "
    "or title and link provenance.",
]


def is_blocked_host(host: str) -> bool:
    host = host.lower().rstrip(".")
    return any(host == h or host.endswith("." + h) for h in BLOCKED_PLATFORM_HOSTS)
