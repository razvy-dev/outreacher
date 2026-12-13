"""Fast evaluation script for cultural risk and calendar fit guardrails.

Usage:
  uv run python scripts/eval_cultural_calendar_guardrails.py --dry-run
  uv run python scripts/eval_cultural_calendar_guardrails.py --live --country RO --start-date 2026-12-24 --end-date 2026-12-27
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.modules.cultural_guardrails.calendar_adapter import (
    HolidayFetchResult,
    OpenHolidaysAdapter,
    RawHolidayRecord,
)
from app.modules.cultural_guardrails.calendar_service import CalendarFitService
from app.modules.cultural_guardrails.cultural_service import (
    CulturalRiskCandidate,
    CulturalRiskService,
    LlmCulturalCandidateDetector,
)
from app.modules.cultural_guardrails.schemas import AudienceSnapshot


class _FixtureHolidayProvider:
    async def fetch_holidays(
        self,
        *,
        country_code: str,
        start_date: date,
        end_date: date,
        language_code: str | None = None,
    ) -> HolidayFetchResult:
        now = datetime.now(UTC)
        return HolidayFetchResult(
            source_available=True,
            records=[
                RawHolidayRecord(
                    record_id="fixture:remembrance:1",
                    title="National Remembrance Day",
                    category="public_holiday",
                    holiday_type="Public",
                    start_date=start_date,
                    end_date=start_date,
                    country_code=country_code,
                    nationwide=True,
                    source_name="FixtureCalendar",
                    source_url="https://openholidaysapi.org/PublicHolidays",
                    retrieved_at=now,
                ),
                RawHolidayRecord(
                    record_id="fixture:school_break:1",
                    title="Winter School Holiday",
                    category="school_holiday",
                    holiday_type="School",
                    start_date=start_date,
                    end_date=end_date,
                    country_code=country_code,
                    nationwide=False,
                    source_name="FixtureCalendar",
                    source_url="https://openholidaysapi.org/SchoolHolidays",
                    retrieved_at=now,
                ),
            ],
        )


class _FixtureCulturalDetector:
    async def detect_candidates(
        self,
        *,
        country_code: str,
        country_name: str,
        language_code: str | None,
        event_format: str,
        segments: list[dict[str, object]],
        prompt_content: str,
    ) -> list[CulturalRiskCandidate]:
        return [
            CulturalRiskCandidate(
                scope="campaign_copy",
                category="language_idiom",
                severity="medium",
                target_excerpt="break a leg",
                context_classification="literal_endorsement",
                explanation="Idiom may translate awkwardly literally; needs human review.",
                recommendation="rephrase",
                suggested_alternative="wishing you great success",
                confidence="low",
                source_tier="model_hypothesis",
            ),
            CulturalRiskCandidate(
                scope="campaign_copy",
                category="religious_historical",
                severity="high",
                target_excerpt="avoid this taboo gesture",
                context_classification="negation",
                explanation="Negated mention of a sensitive gesture; context is cautionary.",
                recommendation="human_review",
                confidence="high",
                source_tier="verified_official",
            ),
        ]


async def _run(args: argparse.Namespace) -> int:
    start_d = date.fromisoformat(args.start_date)
    end_d = date.fromisoformat(args.end_date)
    audience = AudienceSnapshot(
        icp_name="Families with kids",
        age_min=8,
        age_max=45,
        minors_share=35.0,
        group_types=["family"],
        payer="parents",
    )

    if args.dry_run:
        calendar_service = CalendarFitService(provider=_FixtureHolidayProvider())
        cultural_service = CulturalRiskService(detector=_FixtureCulturalDetector())
    else:
        calendar_service = CalendarFitService(provider=OpenHolidaysAdapter())
        api_key_setting = {
            "openai": settings.OPENAI_API_KEY,
            "anthropic": settings.ANTHROPIC_API_KEY,
            "gemini": settings.GEMINI_API_KEY,
        }.get(settings.AI_PROVIDER)
        detector = (
            LlmCulturalCandidateDetector(
                provider=settings.AI_PROVIDER,
                api_key=api_key_setting.get_secret_value(),
                model=settings.AI_MODEL,
            )
            if api_key_setting and api_key_setting.get_secret_value()
            else None
        )
        cultural_service = CulturalRiskService(detector=detector)

    calendar_result = await calendar_service.assess(
        country_code=args.country,
        start_date=start_d,
        end_date=end_d,
        event_format=args.event_format,
        audience=audience,
    )
    cultural_result = await cultural_service.assess(
        country_code=args.country,
        country_name=args.country,
        language_code=args.language,
        event_format=args.event_format,
        segments=[
            {
                "scope": "campaign_copy",
                "text": "Guaranteed miracle! Break a leg and avoid this taboo gesture.",
            }
        ],
        org_prohibited_terms=["guaranteed miracle"],
    )

    output = {
        "mode": "dry-run" if args.dry_run else "live",
        "country": args.country,
        "calendar_fit": calendar_result.model_dump(mode="json"),
        "cultural_risk": cultural_result.model_dump(mode="json"),
    }
    sys.stdout.write(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate cultural & calendar guardrails."
    )
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--dry-run", action="store_true", help="Run with deterministic fixtures."
    )
    mode_group.add_argument(
        "--live",
        action="store_true",
        help="Run with OpenHolidaysAPI and configured LLM.",
    )
    parser.add_argument(
        "--country", default="RO", help="ISO 3166-1 alpha-2 country code."
    )
    parser.add_argument(
        "--language", default="ro", help="Optional target language code."
    )
    parser.add_argument(
        "--event-format", default="family_event", help="Campaign/event format."
    )
    parser.add_argument(
        "--start-date", default="2026-12-24", help="Campaign start date (YYYY-MM-DD)."
    )
    parser.add_argument(
        "--end-date", default="2026-12-27", help="Campaign end date (YYYY-MM-DD)."
    )
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
