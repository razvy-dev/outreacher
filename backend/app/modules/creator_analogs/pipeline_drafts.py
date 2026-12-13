"""Job body: generate outreach drafts for human review (CA03). Never sends anything."""

import uuid

from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.core.exceptions import AppError
from app.infrastructure.research.public_web import sanitize_public_text
from app.modules.creator_analogs.ai import CreatorAnalogsAI
from app.modules.creator_analogs.constants import (
    NODE_CANDIDATES,
    NODE_OUTREACH,
    SCHEMA_OUTREACH,
)
from app.modules.creator_analogs.drafts import (
    GeneratedDraft,
    draft_id_for,
    is_protected,
    merge_generated,
)
from app.modules.creator_analogs.email_rules import EMAIL_RE
from app.modules.creator_analogs.llm_contracts import OutreachDraftsOut
from app.modules.creator_analogs.payloads import (
    now_utc,
    parse_artifact,
    previous_revision,
    require_confirmed_role,
)
from app.modules.creator_analogs.repository import CreatorAnalogsRepository
from app.modules.creator_analogs.schemas import (
    CreatorCandidate,
    CreatorCandidatesPayload,
    EvidenceItem,
    OutreachDraftsPayload,
)


def _candidate_context(
    candidate: CreatorCandidate, evidence: dict[str, EvidenceItem]
) -> tuple[dict[str, object], set[str]]:
    """Model-facing view: never the email and never fetched-page excerpts."""
    ids = set(candidate.identity_evidence_ids)
    for signal in candidate.signals:
        ids.update(signal.evidence_ids)
    items = [
        evidence[i]
        for i in sorted(ids)
        if i in evidence and evidence[i].kind == "search_citation"
    ]
    context: dict[str, object] = {
        "candidate_id": candidate.candidate_id,
        "name": candidate.name,
        "category": candidate.category,
        "summary": candidate.summary,
        "signals": [
            s.model_dump(
                include={"key", "status", "rating", "value", "summary", "evidence_ids"}
            )
            for s in candidate.signals
        ],
        "evidence": [
            {
                "evidence_id": e.evidence_id,
                "url": e.url,
                "title": e.title,
                "excerpt": sanitize_public_text(e.excerpt),
            }
            for e in items
        ],
    }
    return context, {e.evidence_id for e in items}


def _validate(
    out: OutreachDraftsOut,
    candidates: dict[str, CreatorCandidate],
    allowed: dict[str, set[str]],
) -> tuple[list[GeneratedDraft], list[str]]:
    drafts: dict[str, GeneratedDraft] = {}
    warnings: list[str] = []
    for item in out.drafts:
        candidate = candidates.get(item.candidate_id)
        if candidate is None or item.candidate_id in drafts:
            continue
        subject, body = item.subject.strip(), item.body.strip()
        if not subject or not body:
            continue
        if EMAIL_RE.search(subject) or EMAIL_RE.search(body):
            warnings.append(
                f"Draft for {candidate.name} was dropped: it contained an email address."
            )
            continue
        evidence_ids = [
            i
            for i in item.personalization_evidence_ids
            if i in allowed[item.candidate_id]
        ]
        drafts[item.candidate_id] = GeneratedDraft(
            candidate, subject[:200], body[:3000], evidence_ids
        )
    return list(drafts.values()), warnings


async def run_outreach_drafts(
    run_id: uuid.UUID,
    attempt_id: uuid.UUID,
    candidate_ids: list[str],
    deliverables: str | None,
    usage_terms: str | None,
    regenerate: bool,
) -> None:
    with Session(engine) as session:
        repo = CreatorAnalogsRepository(session)
        run = repo.persistence.get_run(run_id)
        role_artifact, role = require_confirmed_role(repo, run)
        ca02 = repo.latest(run_id, NODE_CANDIDATES)
        found = parse_artifact(ca02, CreatorCandidatesPayload)
        if ca02 is None or found is None:
            raise AppError(
                409, "creator_candidates_stale", "Run candidate discovery first."
            )
        ca02_id, ca02_refs = ca02.id, list(ca02.evidence_refs)
        language_code = run.snapshot.get("target_language_code")
        language = str(run.snapshot.get("target_language_name") or language_code or "")
        previous = parse_artifact(
            repo.latest(run_id, NODE_OUTREACH), OutreachDraftsPayload
        )
    wanted = [
        c
        for c in found.candidates
        if c.candidate_id in candidate_ids and not c.dismissed
    ]
    existing = {d.draft_id: d for d in (previous.drafts if previous else [])}
    to_write = [
        c
        for c in wanted
        if regenerate
        or (d := existing.get(draft_id_for(c.candidate_id))) is None
        or not is_protected(d)
    ]
    skipped = [c.name for c in wanted if c not in to_write]
    evidence = {e.evidence_id: e for e in found.evidence}
    contexts: list[dict[str, object]] = []
    allowed: dict[str, set[str]] = {}
    for candidate in to_write:
        context, ids = _candidate_context(candidate, evidence)
        contexts.append(context)
        allowed[candidate.candidate_id] = ids

    generated: list[GeneratedDraft] = []
    warnings = [
        f"Kept the approved or edited draft for {name}; use regenerate to replace it."
        for name in skipped
    ]
    prompt = None
    usage: dict[str, int] = {}
    if to_write:
        out, prompt, usage = await CreatorAnalogsAI().draft_outreach(
            role.model_dump(
                mode="json",
                include={
                    "creator_name",
                    "category",
                    "campaign_role",
                    "public_role",
                    "genre_or_topic",
                    "audience",
                    "style",
                },
            ),
            contexts,
            language or "the language of the target country",
            deliverables,
            usage_terms,
        )
        generated, dropped = _validate(
            out, {c.candidate_id: c for c in to_write}, allowed
        )
        warnings.extend(dropped)

    with Session(engine) as session:
        repo = CreatorAnalogsRepository(session)
        latest = repo.latest(run_id, NODE_OUTREACH)
        merged = merge_generated(
            parse_artifact(latest, OutreachDraftsPayload),
            generated,
            role_artifact_id=role_artifact.id,
            candidates_artifact_id=ca02_id,
            language_code=str(language_code) if language_code else None,
            deliverables=deliverables,
            usage_terms=usage_terms,
            regenerate=regenerate,
            revision=previous_revision(latest) + 1,
            now=now_utc(),
        )
        merged = merged.model_copy(update={"warnings": [*warnings, *merged.warnings]})
        repo.save_job_artifact(
            attempt_id,
            merged.model_dump(mode="json"),
            SCHEMA_OUTREACH,
            ca02_refs,
            merged.warnings,
            provider=settings.AI_PROVIDER,
            model_version=settings.AI_MODEL,
            prompt_id=prompt.prompt_id if prompt else None,
            prompt_hash=prompt.content_hash if prompt else None,
            usage={"llm": usage},
        )
