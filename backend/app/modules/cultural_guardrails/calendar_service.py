"""Country-level calendar fit service (public holidays & school vacations)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from app.modules.cultural_guardrails.calendar_adapter import (
    HolidayDataProvider,
    OpenHolidaysAdapter,
    RawHolidayRecord,
)
from app.modules.cultural_guardrails.prompt_loader import MarkdownPromptLoader
from app.modules.cultural_guardrails.schemas import (
    AudienceSnapshot,
    CalendarFitAssessment,
    CalendarSignal,
)

_SOLEMN_KEYWORDS = (
    "memorial",
    "remembrance",
    "mourning",
    "holocaust",
    "martyr",
    "armistice",
    "good friday",
    "all souls",
    "hero",
    "genocide",
    "tragedy",
    "victims",
    "comemorare",
    "eroilor",
)

_SENSITIVE_RELIGIOUS_KEYWORDS = (
    "ramadan",
    "eid",
    "yom kippur",
    "passover",
    "easter",
    "christmas",
    "diwali",
    "vesak",
    "ashura",
    "hanukkah",
    "orthodox",
)


def _classify_holiday_record(
    record: RawHolidayRecord,
    *,
    event_format: str,
    audience: AudienceSnapshot,
) -> CalendarSignal:
    title_lower = record.title.casefold()
    scope: Literal["national", "partial_country", "unknown"] = (
        "national"
        if record.nationwide is True
        else "partial_country"
        if record.nationwide is False
        else "unknown"
    )
    unknowns: list[str] = []
    if scope != "national":
        unknowns.append(
            "Source does not confirm nationwide applicability across the entire country."
        )

    if record.category == "school_holiday":
        includes_families = audience.includes_families_or_minors
        if includes_families is True and event_format in {
            "family_event",
            "kids_workshop",
            "retail_promo",
            "paid_ad_campaign",
        }:
            return CalendarSignal(
                signal_id=record.record_id,
                signal_type="potentially_favorable",
                category="school_holiday",
                title=record.title,
                start_date=record.start_date,
                end_date=record.end_date,
                country_code=record.country_code,
                scope=scope,
                relevant_audience="families_with_school_children",
                explanation=(
                    f"'{record.title}' overlaps the campaign window. For audiences with families or minors, "
                    "school breaks may increase availability, though travel/schedules vary."
                ),
                recommendation="proceed_with_caution",
                confidence="medium",
                source_tier="verified_official",
                evidence_ids=[record.record_id],
                source_urls=[record.source_url],
                retrieved_at=record.retrieved_at,
                unknowns=unknowns
                + [
                    "School holiday does not guarantee all families are available or not traveling."
                ],
            )
        return CalendarSignal(
            signal_id=record.record_id,
            signal_type="audience_likely_unavailable"
            if includes_families is True
            else "unknown",
            category="school_holiday",
            title=record.title,
            start_date=record.start_date,
            end_date=record.end_date,
            country_code=record.country_code,
            scope=scope,
            relevant_audience="families_with_school_children"
            if includes_families is not False
            else "general_public",
            explanation=(
                f"'{record.title}' is a school holiday period overlapping the campaign dates; "
                "family routines and travel may reduce attendance or attention."
            ),
            recommendation="human_review",
            confidence="medium" if includes_families is not None else "low",
            source_tier="verified_official",
            evidence_ids=[record.record_id],
            source_urls=[record.source_url],
            retrieved_at=record.retrieved_at,
            unknowns=unknowns,
        )

    if any(kw in title_lower for kw in _SOLEMN_KEYWORDS):
        return CalendarSignal(
            signal_id=record.record_id,
            signal_type="sensitive_conflict",
            category="commemoration_mourning",
            title=record.title,
            start_date=record.start_date,
            end_date=record.end_date,
            country_code=record.country_code,
            scope=scope,
            relevant_audience="general_public",
            explanation=(
                f"'{record.title}' is a solemn or commemoration day. Commercial, humorous, or celebratory "
                f"messaging ({event_format}) may be inappropriate or insensitive."
            ),
            recommendation="reschedule"
            if event_format in {"live_event", "concert", "entertainment_event"}
            else "adapt_tone",
            confidence="high" if scope == "national" else "medium",
            source_tier="verified_official",
            evidence_ids=[record.record_id],
            source_urls=[record.source_url],
            retrieved_at=record.retrieved_at,
            unknowns=unknowns,
        )

    if any(kw in title_lower for kw in _SENSITIVE_RELIGIOUS_KEYWORDS):
        return CalendarSignal(
            signal_id=record.record_id,
            signal_type="sensitive_conflict",
            category="religious_cultural_holiday",
            title=record.title,
            start_date=record.start_date,
            end_date=record.end_date,
            country_code=record.country_code,
            scope=scope,
            relevant_audience="observant_communities_and_general_public",
            explanation=(
                f"'{record.title}' is a major religious/cultural observance. Review tone, imagery, "
                "and whether scheduling an event or promotion during this period is appropriate."
            ),
            recommendation="human_review",
            confidence="medium",
            source_tier="verified_official",
            evidence_ids=[record.record_id],
            source_urls=[record.source_url],
            retrieved_at=record.retrieved_at,
            unknowns=unknowns
            + [
                "Audience observance level is not measured; confirm local cultural expectations."
            ],
        )

    return CalendarSignal(
        signal_id=record.record_id,
        signal_type="audience_likely_unavailable",
        category="public_vacation_period",
        title=record.title,
        start_date=record.start_date,
        end_date=record.end_date,
        country_code=record.country_code,
        scope=scope,
        relevant_audience="general_public",
        explanation=(
            f"'{record.title}' is a public holiday overlapping the campaign window. "
            "Public availability and commercial engagement patterns may differ from normal days."
        ),
        recommendation="proceed_with_caution",
        confidence="medium" if scope == "national" else "low",
        source_tier="verified_official",
        evidence_ids=[record.record_id],
        source_urls=[record.source_url],
        retrieved_at=record.retrieved_at,
        unknowns=unknowns,
    )


def _suggest_alternative_windows(
    *,
    start_date: date,
    end_date: date,
    signals: list[CalendarSignal],
) -> list[str]:
    blocking_dates: set[date] = set()
    for signal in signals:
        if signal.signal_type in {"sensitive_conflict", "audience_likely_unavailable"}:
            if signal.start_date and signal.end_date:
                cur = signal.start_date
                while cur <= signal.end_date:
                    blocking_dates.add(cur)
                    cur += timedelta(days=1)
    if not blocking_dates:
        return []
    duration = (end_date - start_date).days
    suggestions: list[str] = []
    for offset_days in (-14, -7, 7, 14):
        cand_start = start_date + timedelta(days=offset_days)
        cand_end = cand_start + timedelta(days=duration)
        if cand_start < date.today():
            continue
        overlaps = any(cand_start <= b <= cand_end for b in blocking_dates)
        if not overlaps:
            suggestions.append(f"{cand_start.isoformat()} to {cand_end.isoformat()}")
        if len(suggestions) >= 3:
            break
    return suggestions


class CalendarFitService:
    """Assess country-level holidays and school breaks for campaign scheduling."""

    def __init__(
        self,
        provider: HolidayDataProvider | None = None,
        prompt_loader: MarkdownPromptLoader | None = None,
    ) -> None:
        self._provider = provider or OpenHolidaysAdapter()
        self._prompt_loader = prompt_loader or MarkdownPromptLoader()

    async def assess(
        self,
        *,
        country_code: str,
        start_date: date | None,
        end_date: date | None,
        event_format: str = "paid_ad_campaign",
        audience: AudienceSnapshot | None = None,
        language_code: str | None = None,
    ) -> CalendarFitAssessment:
        code = country_code.upper()
        aud = audience or AudienceSnapshot()
        prompt_doc = self._prompt_loader.load("calendar_fit", "1.0")

        if start_date is None or end_date is None:
            return CalendarFitAssessment(
                country_code=code,
                event_format=event_format,
                campaign_start_date=start_date,
                campaign_end_date=end_date,
                status="unknown",
                unknowns=[
                    "Campaign start_date and/or end_date are missing; calendar conflict and availability checks cannot run."
                ],
                warnings=["No campaign date range provided."],
                prompt_id=prompt_doc.prompt_id,
                prompt_hash=prompt_doc.content_hash,
            )

        fetch_result = await self._provider.fetch_holidays(
            country_code=code,
            start_date=start_date,
            end_date=end_date,
            language_code=language_code,
        )

        if not fetch_result.source_available and not fetch_result.records:
            return CalendarFitAssessment(
                country_code=code,
                event_format=event_format,
                campaign_start_date=start_date,
                campaign_end_date=end_date,
                status="unknown",
                unknowns=[
                    "Public/school holiday sources were unreachable or unsupported for this country."
                ],
                warnings=fetch_result.warnings + fetch_result.errors,
                prompt_id=prompt_doc.prompt_id,
                prompt_hash=prompt_doc.content_hash,
            )

        signals = [
            _classify_holiday_record(rec, event_format=event_format, audience=aud)
            for rec in fetch_result.records
        ]
        alternatives = _suggest_alternative_windows(
            start_date=start_date,
            end_date=end_date,
            signals=signals,
        )
        has_conflict = any(s.signal_type == "sensitive_conflict" for s in signals)
        has_review = any(
            s.signal_type in {"audience_likely_unavailable", "unknown"} for s in signals
        )
        status: Literal["clear", "review_required", "conflict_detected", "unknown"] = (
            "conflict_detected"
            if has_conflict
            else "review_required"
            if has_review
            else "clear"
        )

        unknowns: list[str] = []
        if aud.includes_families_or_minors is None:
            unknowns.append(
                "Target audience family/minors composition is unknown; school holiday relevance is inferred cautiously."
            )

        return CalendarFitAssessment(
            country_code=code,
            event_format=event_format,
            campaign_start_date=start_date,
            campaign_end_date=end_date,
            status=status,
            signals=signals,
            alternative_windows=alternatives,
            unknowns=unknowns,
            warnings=fetch_result.warnings + fetch_result.errors,
            prompt_id=prompt_doc.prompt_id,
            prompt_hash=prompt_doc.content_hash,
        )
