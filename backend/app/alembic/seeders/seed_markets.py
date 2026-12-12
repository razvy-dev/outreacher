"""Import IAB content and audience taxonomy categories.

Run from ``backend`` with ``python -m app.alembic.seeders.seed_markets``.
"""

import csv
import io
import logging
import uuid
from urllib.request import Request, urlopen

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session

from app.core.database import engine
from app.modules.market.models import Market

CONTENT_VERSION = "3.1"
AUDIENCE_VERSION = "1.1"
CONTENT_URL = (
    "https://raw.githubusercontent.com/InteractiveAdvertisingBureau/Taxonomies/"
    "main/Content%20Taxonomies/Content%20Taxonomy%203.1.tsv"
)
AUDIENCE_URL = (
    "https://raw.githubusercontent.com/InteractiveAdvertisingBureau/Taxonomies/"
    "main/Audience%20Taxonomies/Audience%20Taxonomy%201.1.tsv"
)
ID_NAMESPACE = uuid.UUID("bb9e693c-e970-4f3e-83c4-1eeb537da43f")
logger = logging.getLogger(__name__)


def _read(url: str) -> str:
    request = Request(
        url, headers={"User-Agent": "Outreacher market taxonomy importer"}
    )
    with urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8-sig")


def _market_id(taxonomy: str, source_code: str) -> uuid.UUID:
    return uuid.uuid5(ID_NAMESPACE, f"{taxonomy}:{source_code}")


def parse_content_taxonomy(text: str) -> list[dict[str, object]]:
    # The first line is a human-readable title; the second line contains headers.
    reader = csv.DictReader(
        io.StringIO("\n".join(text.splitlines()[1:])), delimiter="\t"
    )
    rows: list[dict[str, object]] = []
    for row in reader:
        source_code = (row.get("Unique ID") or "").strip()
        name = (row.get("Name") or "").strip()
        if not source_code or not name:
            continue
        parent_code = (row.get("Parent") or "").strip() or None
        tier = next(
            (
                index
                for index in range(4, 0, -1)
                if (row.get(f"Tier {index}") or "").strip()
            ),
            1,
        )
        rows.append(
            {
                "id": _market_id("iab_content", source_code),
                "taxonomy": "iab_content",
                "taxonomy_version": CONTENT_VERSION,
                "source_code": source_code,
                "name": name,
                "parent_id": _market_id("iab_content", parent_code)
                if parent_code
                else None,
                "level": tier,
                "source_url": CONTENT_URL,
            }
        )
    if not rows:
        raise ValueError("IAB Content Taxonomy contained no usable categories")
    return sorted(rows, key=lambda row: int(row["level"]))


def parse_audience_taxonomy(text: str) -> list[dict[str, object]]:
    reader = csv.DictReader(io.StringIO(text), delimiter="\t")
    rows: list[dict[str, object]] = []
    for row in reader:
        source_code = (row.get("Unique ID") or "").strip()
        parent_code = (row.get("Parent ID") or "").strip() or None
        tiers = [(row.get(f"Tier {index}") or "").strip() for index in range(1, 7)]
        populated_tiers = [value for value in tiers if value]
        name = populated_tiers[-1] if populated_tiers else ""
        if not name:
            continue
        # IAB represents each Tier 1 root as a blank-ID row whose Parent ID
        # is the synthetic identifier used by its children.
        if not source_code:
            if not parent_code:
                continue
            source_code = parent_code
            parent_code = None
        rows.append(
            {
                "id": _market_id("iab_audience", source_code),
                "taxonomy": "iab_audience",
                "taxonomy_version": AUDIENCE_VERSION,
                "source_code": source_code,
                "name": name,
                "parent_id": (
                    _market_id("iab_audience", parent_code) if parent_code else None
                ),
                "level": max(1, len(populated_tiers)),
                "source_url": AUDIENCE_URL,
            }
        )
    if not rows:
        raise ValueError("IAB Audience Taxonomy contained no usable categories")
    return sorted(rows, key=lambda row: int(row["level"]))


def _upsert(rows: list[dict[str, object]]) -> None:
    with Session(engine) as session:
        statement = insert(Market).values(rows)
        statement = statement.on_conflict_do_update(
            constraint="uq_market_taxonomy_source_code",
            set_={
                "taxonomy_version": statement.excluded.taxonomy_version,
                "name": statement.excluded.name,
                "parent_id": statement.excluded.parent_id,
                "level": statement.excluded.level,
                "source_url": statement.excluded.source_url,
            },
        )
        session.exec(statement)
        session.commit()


def seed() -> tuple[int, int]:
    content = parse_content_taxonomy(_read(CONTENT_URL))
    audience = parse_audience_taxonomy(_read(AUDIENCE_URL))
    _upsert(content + audience)
    return len(content), len(audience)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    content_count, audience_count = seed()
    logger.info(
        "Seeded %s IAB content and %s IAB audience taxonomy nodes",
        content_count,
        audience_count,
    )
