"""Job body: search analogs in the target country, verify contacts, save CA02."""

import uuid
from collections import Counter
from datetime import UTC, datetime

from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.core.exceptions import AppError
from app.infrastructure.research import openai_web_search
from app.infrastructure.research.contact_pages import ContactPageReader
from app.infrastructure.research.openai_web_search import (
    OpenAIWebSearchClient,
    WebSearchResult,
)
from app.infrastructure.research.public_web import PublicPage
from app.modules.creator_analogs.ai import CreatorAnalogsAI
from app.modules.creator_analogs.constants import (
    ACCESS_LIMITATIONS_BASE,
    ANALOGY_DISCLAIMER,
    MAX_CANDIDATES_VERIFIED,
    MAX_SEARCH_CALLS,
    MIN_CONTACTABLE,
    NODE_CANDIDATES,
    SCHEMA_CANDIDATES,
    VERIFY_DEADLINE_SECONDS,
)
from app.modules.creator_analogs.contact_verification import (
    VerificationOutcome,
    verify_candidates,
)
from app.modules.creator_analogs.library import CreatorLibraryLinker
from app.modules.creator_analogs.payloads import (
    parse_artifact,
    previous_revision,
    require_confirmed_role,
)
from app.modules.creator_analogs.queries import build_discovery_requests
from app.modules.creator_analogs.repository import (
    CreatorAnalogsRepository,
    EvidenceRef,
    source_record_ref,
)
from app.modules.creator_analogs.schemas import (
    EXCLUSION_REASONS,
    CandidatesStatus,
    CreatorCandidate,
    CreatorCandidatesPayload,
    EvidenceItem,
    ExclusionCount,
    SearchStats,
    StatusReason,
)
from app.modules.creator_analogs.verification import (
    CandidateDraft,
    decide_status,
    normalize_candidates,
    order_key,
)
from app.modules.organization.models import Organization
from app.modules.research.service import ResearchService
from app.modules.users.models import User

_LIMITATION_TEXT = {
    "platform_page_not_publicly_readable": "{n} candidate(s) only had social-platform pages, which are not read.",
    "robots_disallowed": "{n} candidate(s) have pages that robots.txt asks automated readers not to fetch.",
    "email_obfuscated": "{n} candidate(s) publish an obfuscated email, which is never decoded.",
    "verification_time_budget_exhausted": "{n} candidate(s) were not checked within the time budget.",
    "fetch_failed": "{n} candidate(s) had pages that could not be fetched.",
}


class _Searched:
    """Search results folded into one de-duplicated evidence catalog."""

    def __init__(self) -> None:
        self.catalog: dict[str, EvidenceItem] = {}
        self.category_by_id: dict[str, str] = {}
        self.dropped: Counter[str] = Counter()
        self.hashes: dict[uuid.UUID, str | None] = {}
        self.calls_failed = 0
        self.calls_succeeded = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.failure_codes: list[str] = []
        self.model = settings.AI_MODEL


def _persist_search(
    user_id: uuid.UUID,
    organization_id: uuid.UUID,
    searches: list[tuple[str, WebSearchResult]],
) -> _Searched:
    searched = _Searched()
    by_url: dict[str, str] = {}
    with Session(engine) as session:
        user = session.get(User, user_id)
        if user is None:
            raise AppError(404, "user_not_found", "User not found.")
        service = ResearchService(session)
        for category, result in searches:
            records = service.record_web_citations(
                current_user=user, organization_id=organization_id, result=result
            )
            searched.calls_succeeded += 1
            searched.input_tokens += result.input_tokens
            searched.output_tokens += result.output_tokens
            searched.dropped.update(result.dropped)
            searched.model = result.model
            for citation, record in zip(result.citations, records, strict=True):
                searched.hashes[record.id] = record.content_hash
                if citation.url in by_url:
                    continue
                evidence_id = f"web-{len(by_url) + 1}"
                by_url[citation.url] = evidence_id
                searched.category_by_id[evidence_id] = category
                searched.catalog[evidence_id] = EvidenceItem(
                    evidence_id=evidence_id,
                    kind="search_citation",
                    excerpt_origin="search_provider_summary",
                    url=citation.url,
                    title=citation.title[:512],
                    publisher=citation.publisher,
                    excerpt=citation.excerpt[:900],
                    source_record_id=record.id,
                    retrieved_at=result.retrieved_at,
                )
    return searched


def _persist_pages(
    organization_id: uuid.UUID,
    country_code: str,
    accepted: list[VerificationOutcome],
) -> dict[str, tuple[uuid.UUID, str | None]]:
    """Store each accepted contact page window as a public-page source record."""
    stored: dict[str, tuple[uuid.UUID, str | None]] = {}
    with Session(engine) as session:
        organization = session.get(Organization, organization_id)
        if organization is None:
            raise AppError(404, "organization_not_found", "Organization not found.")
        service = ResearchService(session)
        for outcome in accepted:
            evidence = outcome.page_evidence
            if evidence is None:
                continue
            page = PublicPage(
                url=evidence.url,
                title=evidence.title,
                publisher=evidence.publisher,
                language_tag="und",
                content_type=outcome.page_content_type,
                excerpt=evidence.excerpt,
                payload={
                    "text": evidence.excerpt,
                    "http_status": outcome.page_http_status,
                    "rendered": False,
                    "purpose": "creator_business_contact",
                },
            )
            record = service.persist_public_page(
                organization=organization,
                page=page,
                category="creator_contact",
                country_code=country_code,
                source_role="general",
                request_metadata={"feature": "creator_analogs"},
                ttl_hours=settings.CAMPAIGN_RESEARCH_SOURCE_TTL_HOURS,
            )
            stored[evidence.evidence_id] = (record.id, record.content_hash)
    return stored


def _assemble(
    outcomes: list[VerificationOutcome],
    searched: _Searched,
    pages: dict[str, tuple[uuid.UUID, str | None]],
) -> tuple[list[CreatorCandidate], list[EvidenceItem]]:
    candidates: list[CreatorCandidate] = []
    referenced: set[str] = set()
    page_items: list[EvidenceItem] = []
    for outcome in outcomes:
        draft, contact, page = outcome.candidate, outcome.contact, outcome.page_evidence
        if contact is None or page is None:
            continue
        candidates.append(
            CreatorCandidate(
                candidate_id=draft.candidate_id,
                name=draft.name,
                category=draft.category,
                summary=draft.summary,
                official_url=draft.official_url,
                profile_urls=draft.profile_urls,
                contact=contact,
                signals=draft.signals,
                evidenced_signal_count=draft.evidenced_count,
                identity_evidence_ids=draft.identity_evidence_ids,
            )
        )
        referenced.update(draft.identity_evidence_ids)
        for signal in draft.signals:
            referenced.update(signal.evidence_ids)
        record = pages.get(page.evidence_id)
        page_items.append(
            page.model_copy(update={"source_record_id": record[0] if record else None})
        )
    candidates.sort(key=lambda c: order_key(c.signals, c.name))
    items = [searched.catalog[i] for i in searched.catalog if i in referenced]
    return candidates, [*items, *page_items]


def _carry_over(
    session: Session,
    repo: CreatorAnalogsRepository,
    run_id: uuid.UUID,
    organization_id: uuid.UUID,
    candidates: list[CreatorCandidate],
) -> list[CreatorCandidate]:
    """Keep dismissals and library links across re-runs; match the library read-only."""
    previous = parse_artifact(
        repo.latest(run_id, NODE_CANDIDATES), CreatorCandidatesPayload
    )
    old = {c.candidate_id: c for c in previous.candidates} if previous else {}
    linker = CreatorLibraryLinker(session)
    result: list[CreatorCandidate] = []
    for candidate in candidates:
        prior = old.get(candidate.candidate_id)
        if prior is not None:
            candidate = candidate.model_copy(
                update={
                    "dismissed": prior.dismissed,
                    "linked_creator_id": prior.linked_creator_id,
                    "library_match": prior.library_match,
                }
            )
        if candidate.linked_creator_id is None:
            existing = linker.find_existing(organization_id, candidate)
            if existing is not None:
                candidate = candidate.model_copy(
                    update={
                        "linked_creator_id": existing.id,
                        "library_match": "existing",
                    }
                )
        result.append(candidate)
    return result


def _limitations(excluded: Counter[str], failed_codes: list[str]) -> list[str]:
    notes = [
        text.format(n=excluded[reason])
        for reason, text in _LIMITATION_TEXT.items()
        if excluded.get(reason)
    ]
    if failed_codes:
        notes.append(
            f"{len(failed_codes)} search call(s) failed ({', '.join(sorted(set(failed_codes)))})."
        )
    return notes


async def run_discovery(
    run_id: uuid.UUID, attempt_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    with Session(engine) as session:
        repo = CreatorAnalogsRepository(session)
        run = repo.persistence.get_run(run_id)
        role_artifact, role = require_confirmed_role(repo, run)
        snapshot = dict(run.snapshot)
        organization_id, country_code = run.organization_id, run.country_code
    country_name = str(snapshot.get("target_country_name") or country_code)
    requests = build_discovery_requests(
        role,
        country_code,
        country_name,
        snapshot.get("target_language_code"),
        str(snapshot.get("source_country_name") or ""),
    )
    client = OpenAIWebSearchClient(max_calls=MAX_SEARCH_CALLS)
    raw = await client.search_many([request for _, request in requests])
    ok = [
        (c, r)
        for (c, _), r in zip(requests, raw, strict=False)
        if isinstance(r, WebSearchResult)
    ]
    errors = [r for r in raw if isinstance(r, AppError)]
    if not ok:
        raise errors[0]
    searched = _persist_search(user_id, organization_id, ok)
    searched.calls_failed = len(requests) - len(ok)
    searched.failure_codes = [e.code for e in errors]

    prompt = None
    llm_usage: dict[str, int] = {}
    kept: list[CandidateDraft] = []
    excluded: Counter[str] = Counter()
    outcomes: list[VerificationOutcome] = []
    if searched.catalog:
        evidence = [
            (item, searched.category_by_id[i]) for i, item in searched.catalog.items()
        ]
        extraction, prompt, llm_usage = await CreatorAnalogsAI().extract_candidates(
            role, country_code, country_name, evidence
        )
        kept, dropped = normalize_candidates(extraction, country_code, searched.catalog)
        excluded.update(dropped)
        kept.sort(key=lambda d: order_key(d.signals, d.name))
        if len(kept) > MAX_CANDIDATES_VERIFIED:
            excluded["over_candidate_cap"] += len(kept) - MAX_CANDIDATES_VERIFIED
            kept = kept[:MAX_CANDIDATES_VERIFIED]
        outcomes = await verify_candidates(
            kept, ContactPageReader(), VERIFY_DEADLINE_SECONDS
        )
    for outcome in outcomes:
        if outcome.exclusion_reason:
            excluded[outcome.exclusion_reason] += 1
    accepted = [o for o in outcomes if o.contact is not None]
    pages = _persist_pages(organization_id, country_code, accepted)
    candidates, evidence_items = _assemble(accepted, searched, pages)

    pages_ok = sum(o.pages_fetched_ok for o in outcomes)
    pages_failed = sum(o.pages_failed for o in outcomes)
    decision: tuple[CandidatesStatus, StatusReason | None, str | None] = (
        decide_status(len(candidates), len(kept), pages_ok)
        if searched.catalog
        else (
            "insufficient_evidence",
            "no_public_evidence_found",
            "The search returned no usable public sources, so no analogs could be shown.",
        )
    )
    run_notes = _limitations(excluded, searched.failure_codes)
    now = datetime.now(UTC)
    with Session(engine) as session:
        repo = CreatorAnalogsRepository(session)
        candidates = _carry_over(session, repo, run_id, organization_id, candidates)
        revision = previous_revision(repo.latest(run_id, NODE_CANDIDATES)) + 1
        payload = _payload(
            revision=revision,
            role_artifact_id=role_artifact.id,
            country_code=country_code,
            country_name=country_name,
            decision=decision,
            candidates=candidates,
            evidence=evidence_items,
            excluded=excluded,
            searched=searched,
            pages=(pages_ok, pages_failed),
            planned=len(requests),
            run_notes=run_notes,
            now=now,
        )
        hashes = dict(searched.hashes)
        hashes.update(dict(pages.values()))
        refs: list[EvidenceRef] = [
            source_record_ref(e.source_record_id, hashes.get(e.source_record_id))
            for e in evidence_items
            if e.source_record_id is not None
        ]
        repo.save_job_artifact(
            attempt_id,
            payload.model_dump(mode="json"),
            SCHEMA_CANDIDATES,
            refs,
            run_notes,
            provider="openai",
            model_version=settings.AI_MODEL,
            prompt_id=prompt.prompt_id if prompt else None,
            prompt_hash=prompt.content_hash if prompt else None,
            usage={
                "search_calls": searched.calls_succeeded,
                "search_input_tokens": searched.input_tokens,
                "search_output_tokens": searched.output_tokens,
                "llm": llm_usage,
                "pages_fetched": pages_ok,
            },
        )


def _payload(
    *,
    revision: int,
    role_artifact_id: uuid.UUID,
    country_code: str,
    country_name: str,
    decision: tuple[CandidatesStatus, StatusReason | None, str | None],
    candidates: list[CreatorCandidate],
    evidence: list[EvidenceItem],
    excluded: Counter[str],
    searched: _Searched,
    pages: tuple[int, int],
    planned: int,
    run_notes: list[str],
    now: datetime,
) -> CreatorCandidatesPayload:
    status, reason, message = decision
    return CreatorCandidatesPayload(
        revision=revision,
        role_artifact_id=role_artifact_id,
        target_country_code=country_code,
        target_country_name=country_name,
        status=status,
        status_reason=reason,
        status_message=message,
        minimum_required=MIN_CONTACTABLE,
        contactable_count=len(candidates),
        candidates=candidates,
        evidence=evidence,
        excluded=[
            ExclusionCount(reason=reason_key, count=excluded[reason_key])
            for reason_key in EXCLUSION_REASONS
            if excluded.get(reason_key)
        ],
        search=SearchStats(
            adapter_version=openai_web_search.ADAPTER_VERSION,
            model=searched.model,
            calls_planned=planned,
            calls_succeeded=searched.calls_succeeded,
            calls_failed=searched.calls_failed,
            citations_kept=len(searched.catalog),
            citations_dropped=dict(searched.dropped),
            pages_fetched=pages[0],
            pages_failed=pages[1],
        ),
        access_limitations=[*ACCESS_LIMITATIONS_BASE, *run_notes],
        analogy_disclaimer=ANALOGY_DISCLAIMER,
        generated_at=now,
        updated_at=now,
    )
