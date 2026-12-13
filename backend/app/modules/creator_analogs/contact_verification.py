"""Verify, per candidate, that a business email is published on a public page.

The email must be found by regex over a page this process fetched itself, on a
page that names the creator (host or title) or on a contact page linked from it.
The model is never asked for, and can never supply, an email address.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

from app.infrastructure.research.contact_pages import (
    ContactPage,
    ContactPageError,
    ContactPageReader,
)
from app.modules.creator_analogs.constants import (
    FETCH_CONCURRENCY,
    MAX_PAGES_PER_CANDIDATE,
    is_blocked_host,
)
from app.modules.creator_analogs.email_rules import (
    CONTACT_LINK_KEYWORDS,
    ClassifiedEmail,
    OwnBasis,
    Relation,
    classify_email,
    email_names_creator,
    excerpt_around,
    filter_email,
    page_is_creators_own,
    pick_contact,
)
from app.modules.creator_analogs.materials import fold
from app.modules.creator_analogs.schemas import BusinessContact, EvidenceItem
from app.modules.creator_analogs.verification import CandidateDraft

MAX_FOLLOW_UPS = 2
MAX_START_URLS = 2


@dataclass
class VerificationOutcome:
    candidate: CandidateDraft
    contact: BusinessContact | None = None
    page_evidence: EvidenceItem | None = None
    page_http_status: int = 200
    page_content_type: str = "text/html"
    exclusion_reason: str | None = None
    pages_fetched_ok: int = 0
    pages_failed: int = 0


def _reason_for(code: str) -> str:
    if code in ("robots_disallowed", "platform_page_not_publicly_readable"):
        return code
    return "fetch_failed"


def _classify_page(page: ContactPage, relation: Relation) -> list[ClassifiedEmail]:
    items: list[ClassifiedEmail] = []
    for found in page.emails:
        if not filter_email(found.email):
            continue
        label = classify_email(
            found.email,
            found.context,
            found.anchor_text,
            page.url,
            page.title,
            found.via_mailto,
            relation,
        )
        items.append(
            ClassifiedEmail(
                found.email, label, found.via_mailto, found.context, found.anchor_text
            )
        )
    return items


def _follow_up_urls(page: ContactPage, visited: set[str]) -> list[str]:
    host = (urlsplit(page.url).hostname or "").lower()
    same_host: list[str] = []
    external: list[str] = []
    for anchor in page.anchors:
        parts = urlsplit(anchor.href)
        if parts.scheme != "https" or not parts.hostname:
            continue
        haystack = fold(f"{anchor.text} {parts.path}")
        if not any(k in haystack for k in CONTACT_LINK_KEYWORDS):
            continue
        target = anchor.href.split("#", 1)[0]
        if target in visited or target == page.url:
            continue
        if is_blocked_host(parts.hostname):
            continue
        bucket = same_host if parts.hostname.lower() == host else external
        if target not in bucket:
            bucket.append(target)
    return [*same_host, *external]


def _build_contact(
    candidate: CandidateDraft,
    page: ContactPage,
    primary: ClassifiedEmail,
    others: list[str],
    relation: Relation,
    linked_from: str | None,
    now: datetime,
) -> tuple[BusinessContact, EvidenceItem] | None:
    visible = fold(page.text)
    if primary.email not in visible and not primary.via_mailto:
        return None  # hard assertion: the address must be on the fetched page
    excerpt = excerpt_around(page.text, primary.email, primary.anchor_text)
    evidence_id = f"page-{candidate.candidate_id}"
    host = urlsplit(page.url).hostname or ""
    contact = BusinessContact(
        email=primary.email,
        source_url=page.url,
        source_title=page.title or host,
        source_excerpt=excerpt,
        source_relation=relation,
        linked_from_url=linked_from,
        business_label=primary.label or "contact_page",
        evidence_id=evidence_id,
        retrieved_at=now,
        other_emails_on_page=others,
    )
    evidence = EvidenceItem(
        evidence_id=evidence_id,
        kind="fetched_page",
        excerpt_origin="page_text",
        url=page.url,
        title=page.title or host,
        publisher=host,
        excerpt=excerpt,
        retrieved_at=now,
    )
    return contact, evidence


async def _verify_one(
    candidate: CandidateDraft, reader: ContactPageReader
) -> VerificationOutcome:
    outcome = VerificationOutcome(candidate)
    start = [
        u
        for u in [candidate.official_url, *(p.url for p in candidate.profile_urls)]
        if u
    ]
    fetchable = [u for u in start if not is_blocked_host(urlsplit(u).hostname or "")]
    if not fetchable:
        outcome.exclusion_reason = (
            "platform_page_not_publicly_readable" if start else "no_fetchable_own_page"
        )
        return outcome
    visited: set[str] = set()
    errors: list[str] = []
    own: ContactPage | None = None
    basis: OwnBasis | None = None
    reads = 0
    for url in fetchable[:MAX_START_URLS]:
        visited.add(url)
        reads += 1
        try:
            page = await reader.read(url)
        except ContactPageError as exc:
            errors.append(str(exc))
            outcome.pages_failed += 1
            continue
        outcome.pages_fetched_ok += 1
        found_basis = page_is_creators_own(candidate.name, page.url, page.title)
        if found_basis == "host":
            own, basis = page, found_basis
            break
        if found_basis == "title" and own is None:
            own, basis = page, found_basis
    if own is None:
        if outcome.pages_fetched_ok:
            outcome.exclusion_reason = "own_page_not_confirmed"
        else:
            outcome.exclusion_reason = _reason_for(
                errors[0] if errors else "fetch_failed"
            )
        return outcome

    now = datetime.now(UTC)
    seen_emails = 0
    obfuscated = own.obfuscated_email_present

    def try_page(
        page: ContactPage, relation: Relation, linked_from: str | None
    ) -> bool:
        nonlocal seen_emails
        items = _classify_page(page, relation)
        if basis == "title":
            # A title-only match proves little: keep only addresses tied to the name.
            items = [
                item
                for item in items
                if email_names_creator(candidate.name, item.email, item.context)
            ]
        seen_emails += len(items)
        primary, others = pick_contact(items)
        if primary is None:
            return False
        built = _build_contact(
            candidate, page, primary, others, relation, linked_from, now
        )
        if built is None:
            return False
        outcome.contact, outcome.page_evidence = built
        outcome.page_http_status = page.http_status
        outcome.page_content_type = page.content_type
        return True

    if try_page(own, "own_page", None):
        return outcome
    if basis == "title":
        outcome.exclusion_reason = "own_page_not_confirmed"
        return outcome
    follow_ups = 0
    for url in _follow_up_urls(own, visited):
        if follow_ups >= MAX_FOLLOW_UPS or reads >= MAX_PAGES_PER_CANDIDATE:
            break
        visited.add(url)
        reads += 1
        try:
            linked = await reader.read(url)
        except ContactPageError:
            outcome.pages_failed += 1
            continue
        follow_ups += 1
        outcome.pages_fetched_ok += 1
        obfuscated = obfuscated or linked.obfuscated_email_present
        if try_page(linked, "linked_business_page", own.url):
            return outcome
    if seen_emails:
        outcome.exclusion_reason = "email_not_business_labeled"
    elif obfuscated:
        outcome.exclusion_reason = "email_obfuscated"
    else:
        outcome.exclusion_reason = "no_email_on_page"
    return outcome


async def verify_candidates(
    candidates: list[CandidateDraft],
    reader: ContactPageReader,
    deadline_s: float,
) -> list[VerificationOutcome]:
    """Verify all candidates under a shared concurrency limit and time budget."""
    if not candidates:
        return []
    slots = asyncio.Semaphore(FETCH_CONCURRENCY)

    async def run(candidate: CandidateDraft) -> VerificationOutcome:
        async with slots:
            return await _verify_one(candidate, reader)

    tasks = [asyncio.create_task(run(c)) for c in candidates]
    done, pending = await asyncio.wait(tasks, timeout=deadline_s)
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)
    outcomes: list[VerificationOutcome] = []
    for candidate, task in zip(candidates, tasks, strict=True):
        if task in pending:
            reason = "verification_time_budget_exhausted"
        elif task.cancelled() or task.exception() is not None:
            reason = "fetch_failed"
        else:
            outcomes.append(task.result())
            continue
        outcomes.append(VerificationOutcome(candidate, exclusion_reason=reason))
    return outcomes
