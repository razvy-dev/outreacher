"""Free public & school holiday adapters (OpenHolidaysAPI + Nager.Date fallback)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, Literal, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field


class RawHolidayRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    record_id: str
    title: str
    category: Literal["public_holiday", "school_holiday"]
    holiday_type: str = "public"
    start_date: date
    end_date: date
    country_code: str = Field(min_length=2, max_length=2)
    nationwide: bool | None = None
    source_name: str
    source_url: str
    retrieved_at: datetime


class HolidayFetchResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    records: list[RawHolidayRecord] = Field(default_factory=list)
    source_available: bool = True
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class HolidayDataProvider(Protocol):
    async def fetch_holidays(
        self,
        *,
        country_code: str,
        start_date: date,
        end_date: date,
        language_code: str | None = None,
    ) -> HolidayFetchResult: ...


def _extract_localized_name(names: Any, fallback: str) -> str:
    if isinstance(names, list):
        for item in names:
            if (
                isinstance(item, dict)
                and item.get("language") == "EN"
                and item.get("text")
            ):
                return str(item["text"])
        for item in names:
            if isinstance(item, dict) and item.get("text"):
                return str(item["text"])
    return fallback


class OpenHolidaysAdapter:
    """Fetch country-level public and school holidays from OpenHolidaysAPI with Nager.Date fallback."""

    OPEN_HOLIDAYS_BASE = "https://openholidaysapi.org"
    NAGER_BASE = "https://date.nager.at/api/v3"

    def __init__(self, timeout_s: float = 8.0) -> None:
        self._timeout_s = timeout_s

    async def fetch_holidays(
        self,
        *,
        country_code: str,
        start_date: date,
        end_date: date,
        language_code: str | None = None,
    ) -> HolidayFetchResult:
        code = country_code.upper()
        lang = (language_code or "EN").upper()[:2]
        retrieved_at = datetime.now(UTC)
        records: list[RawHolidayRecord] = []
        warnings: list[str] = []
        errors: list[str] = []
        openholidays_ok = False

        async with httpx.AsyncClient(timeout=self._timeout_s) as client:
            for endpoint, category in (
                ("PublicHolidays", "public_holiday"),
                ("SchoolHolidays", "school_holiday"),
            ):
                url = f"{self.OPEN_HOLIDAYS_BASE}/{endpoint}"
                params = {
                    "countryIsoCode": code,
                    "validFrom": start_date.isoformat(),
                    "validTo": end_date.isoformat(),
                    "languageIsoCode": lang,
                }
                try:
                    resp = await client.get(url, params=params)
                    if resp.status_code == 200:
                        openholidays_ok = True
                        payload = resp.json()
                        if isinstance(payload, list):
                            for idx, item in enumerate(payload):
                                if not isinstance(item, dict):
                                    continue
                                s_raw = item.get("startDate")
                                e_raw = item.get("endDate") or s_raw
                                if not s_raw:
                                    continue
                                title = _extract_localized_name(
                                    item.get("name"), f"{category}_{idx}"
                                )
                                records.append(
                                    RawHolidayRecord(
                                        record_id=f"openholidays:{code}:{endpoint}:{item.get('id', idx)}",
                                        title=title,
                                        category=category,  # type: ignore[arg-type]
                                        holiday_type=str(item.get("type") or category),
                                        start_date=date.fromisoformat(str(s_raw)[:10]),
                                        end_date=date.fromisoformat(str(e_raw)[:10]),
                                        country_code=code,
                                        nationwide=item.get("nationwide")
                                        if isinstance(item.get("nationwide"), bool)
                                        else None,
                                        source_name="OpenHolidaysAPI",
                                        source_url=str(resp.url),
                                        retrieved_at=retrieved_at,
                                    )
                                )
                    elif resp.status_code in {400, 404}:
                        warnings.append(
                            f"OpenHolidaysAPI {endpoint} returned {resp.status_code} for {code}."
                        )
                    else:
                        errors.append(
                            f"OpenHolidaysAPI {endpoint} failed with HTTP {resp.status_code}."
                        )
                except httpx.HTTPError as exc:
                    errors.append(
                        f"OpenHolidaysAPI {endpoint} request error: {type(exc).__name__}"
                    )

            if not openholidays_ok:
                nager_records, nager_warnings, nager_errors = await self._fetch_nager(
                    client=client,
                    country_code=code,
                    start_date=start_date,
                    end_date=end_date,
                    retrieved_at=retrieved_at,
                )
                records.extend(nager_records)
                warnings.extend(nager_warnings)
                errors.extend(nager_errors)
                if nager_records or not nager_errors:
                    warnings.append(
                        "School holiday coverage unavailable via Nager.Date fallback; school breaks are unknown."
                    )

        source_available = openholidays_ok or bool(records) or not errors
        return HolidayFetchResult(
            records=records,
            source_available=source_available,
            warnings=warnings,
            errors=errors,
        )

    async def _fetch_nager(
        self,
        *,
        client: httpx.AsyncClient,
        country_code: str,
        start_date: date,
        end_date: date,
        retrieved_at: datetime,
    ) -> tuple[list[RawHolidayRecord], list[str], list[str]]:
        records: list[RawHolidayRecord] = []
        warnings: list[str] = []
        errors: list[str] = []
        years = range(start_date.year, end_date.year + 1)
        for year in years:
            url = f"{self.NAGER_BASE}/PublicHolidays/{year}/{country_code}"
            try:
                resp = await client.get(url)
                if resp.status_code == 200:
                    payload = resp.json()
                    if isinstance(payload, list):
                        for idx, item in enumerate(payload):
                            if not isinstance(item, dict) or not item.get("date"):
                                continue
                            h_date = date.fromisoformat(str(item["date"])[:10])
                            if not (start_date <= h_date <= end_date):
                                continue
                            title = str(
                                item.get("localName")
                                or item.get("name")
                                or f"holiday_{idx}"
                            )
                            records.append(
                                RawHolidayRecord(
                                    record_id=f"nager:{country_code}:{h_date.isoformat()}:{idx}",
                                    title=title,
                                    category="public_holiday",
                                    holiday_type=",".join(item.get("types", []))
                                    if isinstance(item.get("types"), list)
                                    else "Public",
                                    start_date=h_date,
                                    end_date=h_date,
                                    country_code=country_code,
                                    nationwide=item.get("global")
                                    if isinstance(item.get("global"), bool)
                                    else None,
                                    source_name="Nager.Date",
                                    source_url=url,
                                    retrieved_at=retrieved_at,
                                )
                            )
                elif resp.status_code == 404:
                    warnings.append(
                        f"Nager.Date does not support country {country_code}."
                    )
                else:
                    errors.append(
                        f"Nager.Date returned HTTP {resp.status_code} for {country_code}."
                    )
            except httpx.HTTPError as exc:
                errors.append(f"Nager.Date request error: {type(exc).__name__}")
        return records, warnings, errors
