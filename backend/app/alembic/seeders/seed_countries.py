"""Import countries.dev ISO country records.

Run from ``backend`` with ``python -m app.alembic.seeders.seed_countries``.
"""

import json
import logging
from urllib.request import Request, urlopen

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, delete

from app.core.database import engine
from app.modules.country.models import Country

SOURCE_URL = "https://countries.dev/countries?fields=name,alpha2Code,alpha3Code,capital,region,subregion"
logger = logging.getLogger(__name__)


def fetch_countries() -> list[dict[str, str | None]]:
    request = Request(
        SOURCE_URL, headers={"User-Agent": "Outreacher reference data seeder"}
    )
    with urlopen(request, timeout=30) as response:
        records = json.loads(response.read())
    if not isinstance(records, list):
        raise ValueError("countries.dev returned an unexpected response")

    parsed: list[dict[str, str | None]] = []
    for record in records:
        alpha2 = str(record.get("alpha2Code", "")).upper()
        alpha3 = str(record.get("alpha3Code", "")).upper()
        name = str(record.get("name", "")).strip()
        if len(alpha2) != 2 or len(alpha3) != 3 or not name:
            continue
        parsed.append(
            {
                "alpha2_code": alpha2,
                "alpha3_code": alpha3,
                "name": name,
                "capital": record.get("capital") or None,
                "region": record.get("region") or None,
                "subregion": record.get("subregion") or None,
            }
        )
    if not parsed:
        raise ValueError("countries.dev returned no usable ISO country records")
    return parsed


def seed() -> int:
    rows = fetch_countries()
    codes = [row["alpha2_code"] for row in rows]
    with Session(engine) as session:
        statement = insert(Country).values(rows)
        statement = statement.on_conflict_do_update(
            index_elements=[Country.alpha2_code],
            set_={
                "alpha3_code": statement.excluded.alpha3_code,
                "name": statement.excluded.name,
                "capital": statement.excluded.capital,
                "region": statement.excluded.region,
                "subregion": statement.excluded.subregion,
            },
        )
        session.exec(statement)
        session.exec(delete(Country).where(Country.alpha2_code.not_in(codes)))
        session.commit()
    return len(rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("Seeded %s country records from countries.dev", seed())
