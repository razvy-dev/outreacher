"""Apply a human decision to the source creator role (pure)."""

import uuid
from datetime import datetime

from app.core.exceptions import AppError
from app.modules.creator_analogs.schemas import (
    ROLE_FIELDS,
    FieldProvenance,
    RoleEvidence,
    RoleField,
    SourceCreatorRolePayload,
    SourceRoleDecision,
)

NO_CREATOR_REASON = "Marked by you: the source campaign has no creator to match."


def _clean(value: str | None) -> str | None:
    return " ".join(value.split()) if value and value.strip() else None


def _blank(now: datetime) -> SourceCreatorRolePayload:
    return SourceCreatorRolePayload(
        revision=1,
        status="unknown",
        field_provenance=dict.fromkeys(ROLE_FIELDS, "unknown"),
        updated_at=now,
    )


def build_role_decision(
    previous: SourceCreatorRolePayload | None,
    data: SourceRoleDecision,
    user_id: uuid.UUID,
    now: datetime,
) -> tuple[SourceCreatorRolePayload, str]:
    """Return the new payload and the approval decision ('approved'|'overridden'|'rejected')."""
    base = previous or _blank(now)
    common = {
        "revision": (previous.revision if previous else 0) + 1,
        "confirmed_by_user_id": user_id,
        "confirmed_at": now,
        "confirmation_note": _clean(data.note),
        "updated_at": now,
    }
    if data.decision == "no_creator":
        payload = base.model_copy(
            update={
                **common,
                "status": "no_creator",
                "unknown_reason": NO_CREATOR_REASON,
            }
        )
        return payload, "rejected"

    name = _clean(data.creator_name)
    if not name or data.category is None:
        raise AppError(
            422,
            "creator_role_invalid",
            "A creator name and category are required to confirm the role.",
        )
    submitted: dict[str, str | None] = {
        "creator_name": name,
        "category": data.category,
        "campaign_role": _clean(data.campaign_role),
        "public_role": _clean(data.public_role),
        "genre_or_topic": _clean(data.genre_or_topic),
        "audience": _clean(data.audience),
        "style": _clean(data.style),
    }
    provenance: dict[str, FieldProvenance] = dict(base.field_provenance)
    edited: list[RoleField] = list(base.user_edited_fields)
    changed: list[str] = []
    for field in ROLE_FIELDS:
        if submitted[field] != getattr(base, field):
            changed.append(field)
            provenance[field] = "user" if submitted[field] else "unknown"
            if field not in edited:
                edited.append(field)
    evidence: list[RoleEvidence] = []
    for item in base.evidence:
        remaining = [s for s in item.supports if s not in changed]
        if remaining:
            evidence.append(item.model_copy(update={"supports": remaining}))
    payload = base.model_copy(
        update={
            **common,
            **submitted,
            "status": "confirmed",
            "unknown_reason": None,
            "field_provenance": provenance,
            "user_edited_fields": edited,
            "evidence": evidence,
        }
    )
    return payload, "overridden" if changed else "approved"
