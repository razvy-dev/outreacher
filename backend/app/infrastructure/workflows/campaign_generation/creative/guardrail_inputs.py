"""Read the country cultural/calendar guardrail artifacts from run state.

The Taskiq pipeline assesses the guardrails before a run executes and persists
them as ``localize_campaign_guardrails`` (campaign copy + calendar fit) and
``localize_short_guardrails:<short id>`` (the focus Short) artifacts. Their
payloads are seeded into ``node_outputs`` (and hydrated back on resume), so
N14 can steer the copy away from confirmed prohibitions and N17/N18 can
escalate the evaluation status (``nodes.evaluate_draft``).
"""

from typing import Any, Literal
from uuid import UUID

from app.infrastructure.workflows.campaign_generation.creative.inputs import output
from app.infrastructure.workflows.campaign_generation.runtime import focus_short
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

CAMPAIGN_GUARDRAIL_NODE = "localize_campaign_guardrails"
SHORT_GUARDRAIL_PREFIX = "localize_short_guardrails:"
CALENDAR_NOTE_SIGNALS = {"sensitive_conflict", "audience_likely_unavailable"}

CulturalStatus = Literal["clear", "review_required", "blocked"]
CalendarStatus = Literal["clear", "review_required", "conflict_detected", "unknown"]


def short_guardrail_node(short_id: UUID) -> str:
    return f"{SHORT_GUARDRAIL_PREFIX}{short_id}"


def _short_payload(state: CampaignGenerationState) -> dict[str, Any]:
    short = focus_short(state)
    if short is None:
        return {}
    return output(state, short_guardrail_node(short.source_short_id))


def _cultural_status(*values: object) -> CulturalStatus:
    if "blocked" in values:
        return "blocked"
    if "review_required" in values:
        return "review_required"
    return "clear"


def _calendar_status(value: object) -> CalendarStatus:
    if value == "review_required":
        return "review_required"
    if value == "conflict_detected":
        return "conflict_detected"
    if value == "unknown":
        return "unknown"
    return "clear"


def _prohibitions(*payloads: dict[str, Any]) -> list[str]:
    seen: dict[str, str] = {}
    for payload in payloads:
        for item in payload.get("confirmed_prohibitions") or []:
            text = str(item).strip()
            if text:
                seen.setdefault(text.casefold(), text[:500])
    return list(seen.values())[:100]


def evaluation_guardrail_fields(state: CampaignGenerationState) -> dict[str, Any]:
    """``EvaluationDraftInput`` guardrail fields; all ``clear`` when unassessed."""
    bundle = output(state, CAMPAIGN_GUARDRAIL_NODE)
    cultural = bundle.get("cultural_risk") or {}
    short = _short_payload(state)
    return {
        "cultural_risk_status": _cultural_status(
            cultural.get("status"), short.get("status")
        ),
        "calendar_fit_status": _calendar_status(
            (bundle.get("calendar_fit") or {}).get("status")
        )
        if bundle
        else "clear",
        "cultural_prohibitions": _prohibitions(cultural, short),
    }


def copy_guardrail_context(state: CampaignGenerationState) -> dict[str, Any] | None:
    """Compact N14 context: prohibitions to avoid and calendar conflicts."""
    bundle = output(state, CAMPAIGN_GUARDRAIL_NODE)
    if not bundle and not _short_payload(state):
        return None
    fields = evaluation_guardrail_fields(state)
    signals = (bundle.get("calendar_fit") or {}).get("signals") or []
    notes = [
        f"[{sig.get('signal_type')}] {sig.get('title')}: {sig.get('explanation')}"[:500]
        for sig in signals
        if isinstance(sig, dict) and sig.get("signal_type") in CALENDAR_NOTE_SIGNALS
    ][:20]
    return {
        "cultural_risk_status": fields["cultural_risk_status"],
        "calendar_fit_status": fields["calendar_fit_status"],
        "confirmed_cultural_prohibitions": fields["cultural_prohibitions"],
        "calendar_notes": notes,
        "instruction": (
            "Never use the confirmed cultural prohibitions in any copy field, "
            "and avoid messaging that clashes with the calendar notes."
        ),
    }
