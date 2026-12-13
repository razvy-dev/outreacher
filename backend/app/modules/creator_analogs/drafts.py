"""Pure helpers for outreach drafts: merge, edit, decide, staleness. Nothing is sent."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from app.modules.creator_analogs.constants import MAX_DRAFT_VERSIONS, REVIEW_NOTE
from app.modules.creator_analogs.schemas import (
    CreatorCandidate,
    CreatorCandidatesPayload,
    DraftOrigin,
    OutreachDraft,
    OutreachDraftsPayload,
    OutreachDraftVersion,
)


@dataclass(frozen=True)
class GeneratedDraft:
    candidate: CreatorCandidate
    subject: str
    body: str
    evidence_ids: list[str]


def draft_id_for(candidate_id: str) -> str:
    return f"d-{candidate_id}"


def is_protected(draft: OutreachDraft) -> bool:
    """Approved or human-edited drafts are never overwritten without regenerate=true."""
    return draft.status == "approved" or any(
        v.origin == "edited" for v in draft.versions
    )


def cap_versions(versions: list[OutreachDraftVersion]) -> list[OutreachDraftVersion]:
    """Keep at most MAX_DRAFT_VERSIONS, dropping the oldest generated versions first."""
    kept = list(versions)
    while len(kept) > MAX_DRAFT_VERSIONS:
        index = next((i for i, v in enumerate(kept[:-1]) if v.origin == "generated"), 0)
        kept.pop(index)
    return kept


def _append_version(
    draft: OutreachDraft,
    subject: str,
    body: str,
    origin: DraftOrigin,
    user_id: uuid.UUID | None,
    now: datetime,
) -> list[OutreachDraftVersion]:
    number = max((v.version for v in draft.versions), default=0) + 1
    version = OutreachDraftVersion(
        version=number,
        subject=subject[:200],
        body=body[:3000],
        origin=origin,
        created_at=now,
        created_by_user_id=user_id,
    )
    return cap_versions([*draft.versions, version])


def merge_generated(
    previous: OutreachDraftsPayload | None,
    generated: list[GeneratedDraft],
    *,
    role_artifact_id: uuid.UUID,
    candidates_artifact_id: uuid.UUID,
    language_code: str | None,
    deliverables: str | None,
    usage_terms: str | None,
    regenerate: bool,
    revision: int,
    now: datetime,
) -> OutreachDraftsPayload:
    """Merge into the latest payload: other drafts stay, protected ones are skipped."""
    drafts = {d.draft_id: d for d in (previous.drafts if previous else [])}
    warnings: list[str] = []
    for item in generated:
        candidate = item.candidate
        draft_id = draft_id_for(candidate.candidate_id)
        existing = drafts.get(draft_id)
        if existing is not None and is_protected(existing) and not regenerate:
            warnings.append(
                f"Kept the approved or edited draft for {candidate.name}; use regenerate to replace it."
            )
            continue
        base = existing or OutreachDraft(
            draft_id=draft_id,
            candidate_id=candidate.candidate_id,
            candidate_name=candidate.name,
            recipient_email=candidate.contact.email,
            email_source_url=candidate.contact.source_url,
            current_version=0,
            versions=[],
            candidates_artifact_id=candidates_artifact_id,
        )
        versions = _append_version(
            base, item.subject, item.body, "generated", None, now
        )
        drafts[draft_id] = base.model_copy(
            update={
                "candidate_name": candidate.name,
                "recipient_email": candidate.contact.email,
                "email_source_url": candidate.contact.source_url,
                "language_code": language_code,
                "status": "draft",
                "versions": versions,
                "current_version": versions[-1].version,
                "requested_deliverables": deliverables,
                "usage_rights_terms": usage_terms,
                "personalization_evidence_ids": item.evidence_ids,
                "candidates_artifact_id": candidates_artifact_id,
                "decided_by_user_id": None,
                "decided_at": None,
                "decision_note": None,
            }
        )
    return OutreachDraftsPayload(
        revision=revision,
        role_artifact_id=role_artifact_id,
        candidates_artifact_id=candidates_artifact_id,
        drafts=list(drafts.values()),
        review_note=REVIEW_NOTE,
        warnings=warnings,
        updated_at=now,
    )


def replace_draft(
    payload: OutreachDraftsPayload, draft: OutreachDraft, revision: int, now: datetime
) -> OutreachDraftsPayload:
    return payload.model_copy(
        update={
            "revision": revision,
            "updated_at": now,
            "drafts": [
                draft if d.draft_id == draft.draft_id else d for d in payload.drafts
            ],
        }
    )


def apply_edit(
    draft: OutreachDraft,
    subject: str,
    body: str,
    user_id: uuid.UUID,
    now: datetime,
) -> OutreachDraft:
    versions = _append_version(draft, subject, body, "edited", user_id, now)
    return draft.model_copy(
        update={
            "versions": versions,
            "current_version": versions[-1].version,
            "status": "draft",
            "decided_by_user_id": None,
            "decided_at": None,
            "decision_note": None,
        }
    )


def apply_decision(
    draft: OutreachDraft,
    decision: str,
    note: str | None,
    user_id: uuid.UUID,
    now: datetime,
) -> OutreachDraft:
    return draft.model_copy(
        update={
            "status": decision,
            "decided_by_user_id": user_id,
            "decided_at": now,
            "decision_note": note,
        }
    )


def stale_draft_ids(
    drafts: OutreachDraftsPayload, candidates: CreatorCandidatesPayload | None
) -> list[str]:
    """Drafts whose candidate is missing or dismissed in the current candidates list."""
    live = {
        c.candidate_id
        for c in (candidates.candidates if candidates else [])
        if not c.dismissed
    }
    return [d.draft_id for d in drafts.drafts if d.candidate_id not in live]
