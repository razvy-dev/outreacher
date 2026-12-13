"""Pure validation of model output against materials and cited evidence.

Nothing here touches the network or the database. The model never gets to assert
a creator name, a field or a signal without cited evidence that is checked here.
"""

import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlsplit

from app.infrastructure.research.openai_web_search import canonical_url
from app.modules.creator_analogs.constants import MIN_CONTACTABLE
from app.modules.creator_analogs.email_rules import name_in_text
from app.modules.creator_analogs.llm_contracts import (
    CandidateExtractionOut,
    CandidateOut,
    SignalOut,
    SourceRoleProposalOut,
)
from app.modules.creator_analogs.materials import Material, fold
from app.modules.creator_analogs.schemas import (
    CATEGORIES,
    RATINGS,
    ROLE_FIELDS,
    SIGNAL_KEYS,
    CandidatesStatus,
    CreatorCategory,
    CreatorSignal,
    EvidenceItem,
    FieldProvenance,
    MaterialRead,
    ProfileLink,
    RoleEvidence,
    SignalKey,
    SourceCreatorRolePayload,
    StatusReason,
)

WEB_FIELDS = ("category", "public_role", "genre_or_topic", "audience", "style")
NAME_NOT_FOUND = (
    "No creator is named in the campaign copy, transcripts or on-screen text."
)
NO_EVIDENCE = "No cited public evidence."

_PLATFORM_BY_HOST = {
    "instagram.com": "instagram",
    "tiktok.com": "tiktok",
    "youtube.com": "youtube",
    "youtu.be": "youtube",
    "facebook.com": "facebook",
    "fb.com": "facebook",
    "x.com": "x",
    "twitter.com": "x",
    "linkedin.com": "linkedin",
    "threads.net": "threads",
    "snapchat.com": "snapchat",
}
_HANDLE_PLATFORMS = {"instagram", "tiktok", "youtube", "x", "threads", "snapchat"}


@dataclass(frozen=True)
class PublicCitation:
    citation_id: str
    url: str
    title: str
    excerpt: str
    source_record_id: uuid.UUID | None = None


@dataclass(frozen=True)
class CandidateDraft:
    candidate_id: str
    name: str
    category: CreatorCategory
    summary: str | None
    official_url: str | None
    profile_urls: list[ProfileLink]
    identity_evidence_ids: list[str]
    signals: list[CreatorSignal]

    @property
    def evidenced_count(self) -> int:
        return sum(1 for s in self.signals if s.status == "evidenced")


def quote_in_material(quote: str, material_text: str) -> bool:
    folded = fold(quote)
    return len(folded) >= 3 and folded in fold(material_text)


# --------------------------------------------------------------------- role


def _unknown_role(
    reason: str,
    *,
    revision: int,
    now: datetime,
    reads: list[MaterialRead],
    limitations: list[str],
) -> SourceCreatorRolePayload:
    return SourceCreatorRolePayload(
        revision=revision,
        status="unknown",
        field_provenance=dict.fromkeys(ROLE_FIELDS, "unknown"),
        unknown_reason=reason,
        materials_read=reads,
        access_limitations=limitations,
        updated_at=now,
    )


def validate_role_proposal(
    out: SourceRoleProposalOut,
    materials: list[Material],
    citations: list[PublicCitation],
    *,
    revision: int,
    now: datetime,
    reads: list[MaterialRead],
    limitations: list[str],
) -> SourceCreatorRolePayload:
    by_material = {m.material_id: m for m in materials}
    by_citation = {c.citation_id: c for c in citations}
    evidence: list[RoleEvidence] = []
    for raw in out.evidence:
        supports = [f for f in ROLE_FIELDS if f in raw.supports]
        if raw.material_id and raw.material_id in by_material:
            material = by_material[raw.material_id]
            if not quote_in_material(raw.quote, material.text):
                continue
            if not material.citable_for_identity:
                supports = [f for f in supports if f != "creator_name"]
            evidence.append(
                RoleEvidence(
                    evidence_id=f"ev-{len(evidence) + 1}",
                    kind="campaign_material",
                    material_id=material.material_id,
                    label=material.label,
                    quote=raw.quote.strip()[:900],
                    supports=supports,
                )
            )
        elif raw.citation_id and raw.citation_id in by_citation:
            citation = by_citation[raw.citation_id]
            if not quote_in_material(raw.quote, citation.excerpt):
                continue
            evidence.append(
                RoleEvidence(
                    evidence_id=f"ev-{len(evidence) + 1}",
                    kind="web_citation",
                    label=citation.title[:200] or citation.url,
                    quote=raw.quote.strip()[:900],
                    url=citation.url,
                    title=citation.title[:512],
                    source_record_id=citation.source_record_id,
                    supports=supports,
                )
            )
    name = (out.creator_name or "").strip()
    name_evidence = [
        e
        for e in evidence
        if e.kind == "campaign_material"
        and "creator_name" in e.supports
        and name_in_text(name, e.quote)
    ]
    if not out.creator_mentioned or not name or not name_evidence:
        return _unknown_role(
            NAME_NOT_FOUND,
            revision=revision,
            now=now,
            reads=reads,
            limitations=limitations,
        )
    values: dict[str, str | None] = {"creator_name": name[:200]}
    provenance: dict[str, FieldProvenance] = {"creator_name": "materials"}
    campaign_role = (out.campaign_role or "").strip()
    has_role_evidence = any(
        e.kind == "campaign_material" and "campaign_role" in e.supports
        for e in evidence
    )
    values["campaign_role"] = (
        campaign_role[:500] if campaign_role and has_role_evidence else None
    )
    provenance["campaign_role"] = "materials" if values["campaign_role"] else "unknown"
    proposed = {
        "category": out.category if out.category in CATEGORIES else None,
        "public_role": out.public_role,
        "genre_or_topic": out.genre_or_topic,
        "audience": out.audience,
        "style": out.style,
    }
    for key in WEB_FIELDS:
        raw_value = (proposed[key] or "").strip()
        supported = any(
            e.kind == "web_citation" and key in e.supports for e in evidence
        )
        values[key] = raw_value[:300] if raw_value and supported else None
        provenance[key] = "public_source" if values[key] else "unknown"
    used = {e.evidence_id for e in evidence if any(values.get(s) for s in e.supports)}
    kept = [e for e in evidence if e.evidence_id in used]
    return SourceCreatorRolePayload(
        revision=revision,
        status="proposed",
        creator_name=values["creator_name"],
        category=next((c for c in CATEGORIES if c == values["category"]), None),
        campaign_role=values["campaign_role"],
        public_role=values["public_role"],
        genre_or_topic=values["genre_or_topic"],
        audience=values["audience"],
        style=values["style"],
        field_provenance=provenance,
        evidence=kept,
        materials_read=reads,
        access_limitations=limitations,
        proposed_at=now,
        updated_at=now,
    )


# --------------------------------------------------------------- candidates


def candidate_id(country_code: str, name: str) -> str:
    raw = f"{country_code.upper()}|{fold(name)}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _platform_and_handle(url: str) -> tuple[str, str | None]:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    platform = next(
        (
            p
            for h, p in _PLATFORM_BY_HOST.items()
            if host == h or host.endswith("." + h)
        ),
        "web",
    )
    handle = None
    if platform in _HANDLE_PLATFORMS:
        segment = next((s for s in parts.path.split("/") if s), "")
        handle = segment.removeprefix("@") or None
    return platform, handle


def _url_in_catalog(url: str | None, catalog_urls: set[str]) -> str | None:
    if not url:
        return None
    canonical = canonical_url(url)
    return canonical if canonical and canonical in catalog_urls else None


def _join_digit_groups(text: str) -> str:
    """Join digit groups split by whitespace ('1 200 000' -> '1200000')."""
    return re.sub(r"(?<=\d)\s(?=\d)", "", text)


def _first_number(value: str) -> str | None:
    match = re.search(r"\d[\d.,]*", _join_digit_groups(value))
    return match.group(0).rstrip(".,") if match else None


def _number_in_excerpt(number: str, excerpt: str) -> bool:
    """True when ``number`` occurs as a whole numeric token, not inside '2015'."""
    pattern = r"(?<![\d.,])" + re.escape(number) + r"(?![.,]?\d)"
    return re.search(pattern, _join_digit_groups(excerpt)) is not None


def _signal(
    key: SignalKey, raw: SignalOut, catalog: dict[str, EvidenceItem]
) -> CreatorSignal:
    ids = list(dict.fromkeys(i for i in raw.evidence_ids if i in catalog))
    if not ids:
        return CreatorSignal(key=key, status="unknown", unknown_reason=NO_EVIDENCE)
    summary = (raw.summary or "").strip()[:500] or None
    if key == "followers":
        value = (raw.value or "").strip()[:120]
        number = _first_number(value)
        excerpts = [catalog[i].excerpt for i in ids]
        if (
            not value
            or number is None
            or not any(_number_in_excerpt(number, e) for e in excerpts)
        ):
            return CreatorSignal(
                key="followers",
                status="unknown",
                unknown_reason="The cited source does not state this figure.",
            )
        return CreatorSignal(
            key="followers",
            status="evidenced",
            value=value,
            summary=summary,
            evidence_ids=ids,
        )
    rating = next((r for r in RATINGS if r == raw.rating), None)
    if rating is None:
        return CreatorSignal(
            key=key,
            status="unknown",
            unknown_reason="The cited sources do not settle this.",
        )
    return CreatorSignal(
        key=key,
        status="evidenced",
        rating=rating,
        summary=summary,
        evidence_ids=ids,
    )


def _normalize_one(
    raw: CandidateOut,
    country_code: str,
    catalog: dict[str, EvidenceItem],
    catalog_urls: set[str],
) -> tuple[CandidateDraft | None, str | None]:
    name = raw.name.strip()
    category = next((c for c in CATEGORIES if c == raw.category), None)
    if not name or category is None:
        return None, "no_evidence"
    signal_outs = {
        "role_topic": raw.role_topic,
        "style": raw.style,
        "followers": raw.followers,
        "local_popularity": raw.local_popularity,
        "brand_safety": raw.brand_safety,
    }
    identity_ids = [i for i in dict.fromkeys(raw.identity_evidence_ids) if i in catalog]
    cited = set(identity_ids)
    for signal in signal_outs.values():
        cited.update(i for i in signal.evidence_ids if i in catalog)
    if not cited:
        return None, "no_evidence"
    if not any(
        name_in_text(name, f"{catalog[i].title} {catalog[i].excerpt}") for i in cited
    ):
        return None, "name_not_in_evidence"
    signals = [_signal(key, signal_outs[key], catalog) for key in SIGNAL_KEYS]
    role_topic = signals[0]
    if role_topic.status != "evidenced" or role_topic.rating not in (
        "positive",
        "mixed",
    ):
        return None, "no_fit_evidence"
    official = _url_in_catalog(raw.official_url, catalog_urls)
    profiles: list[ProfileLink] = []
    for url in raw.profile_urls:
        kept = _url_in_catalog(url, catalog_urls)
        if kept and kept != official and all(p.url != kept for p in profiles):
            platform, handle = _platform_and_handle(kept)
            profiles.append(ProfileLink(platform=platform, url=kept, handle=handle))
    return (
        CandidateDraft(
            candidate_id=candidate_id(country_code, name),
            name=name[:200],
            category=category,
            summary=(raw.summary or "").strip()[:500] or None,
            official_url=official,
            profile_urls=profiles[:6],
            identity_evidence_ids=identity_ids or sorted(cited)[:3],
            signals=signals,
        ),
        None,
    )


def normalize_candidates(
    out: CandidateExtractionOut,
    country_code: str,
    catalog: dict[str, EvidenceItem],
) -> tuple[list[CandidateDraft], dict[str, int]]:
    """Keep only candidates the cited evidence supports; count why others were dropped."""
    catalog_urls = {u for item in catalog.values() if (u := canonical_url(item.url))}
    kept: list[CandidateDraft] = []
    seen: set[str] = set()
    excluded: dict[str, int] = {}
    for raw in out.candidates:
        draft, reason = _normalize_one(raw, country_code, catalog, catalog_urls)
        if draft is None:
            assert reason is not None
            excluded[reason] = excluded.get(reason, 0) + 1
            continue
        key = fold(draft.name)
        if key in seen:
            continue
        seen.add(key)
        kept.append(draft)
    return kept, excluded


def order_key(signals: list[CreatorSignal], name: str) -> tuple[int, int, str]:
    role = next((s for s in signals if s.key == "role_topic"), None)
    fit = 0 if role is not None and role.rating == "positive" else 1
    evidenced = sum(1 for s in signals if s.status == "evidenced")
    return fit, -evidenced, fold(name)


def decide_status(
    contactable_count: int, extracted_count: int, pages_fetched_ok: int
) -> tuple[CandidatesStatus, StatusReason | None, str | None]:
    if contactable_count >= MIN_CONTACTABLE:
        return "ok", None, None
    if extracted_count > 0 and pages_fetched_ok == 0:
        return (
            "unavailable",
            "candidate_pages_not_accessible",
            "Candidates were found but none of their public pages could be read, "
            "so no contact could be verified.",
        )
    return (
        "insufficient_evidence",
        "fewer_than_minimum_contactable",
        "No contactable creator with a verified public business email was found. "
        "Nothing was invented to fill the gap.",
    )
