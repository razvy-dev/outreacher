"""Import Glottolog 5.4 language records.

Run from ``backend`` with ``python -m app.alembic.seeders.seed_languages``.
Glottolog data is licensed CC BY 4.0; retain attribution to Glottolog.
"""

import csv
import io
import logging
import re
import zipfile
from urllib.request import Request, urlopen

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, delete

from app.core.database import engine
from app.modules.language.models import Language

SOURCE_URL = (
    "https://zenodo.org/records/24104033/files/glottolog_languoid.csv.zip?download=1"
)
CATALOGUE_VERSION = "5.4"
logger = logging.getLogger(__name__)


def fetch_languages() -> list[dict[str, str | list[str] | None]]:
    request = Request(
        SOURCE_URL, headers={"User-Agent": "Outreacher reference data seeder"}
    )
    with urlopen(request, timeout=60) as response:
        archive_bytes = response.read()

    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        csv_name = next(
            (name for name in archive.namelist() if name.endswith(".csv")), None
        )
        if csv_name is None:
            raise ValueError("Glottolog archive contains no CSV file")
        csv_text = archive.read(csv_name).decode("utf-8-sig")

    reader = csv.DictReader(io.StringIO(csv_text))
    required = {"id", "name", "level", "iso639P3code", "country_ids"}
    if not reader.fieldnames or not required.issubset(reader.fieldnames):
        raise ValueError(f"Unexpected Glottolog CSV columns: {reader.fieldnames}")

    parsed: list[dict[str, str | list[str] | None]] = []
    for row in reader:
        if (row.get("level") or "").strip().casefold() != "language":
            continue
        glottocode = (row.get("id") or "").strip()
        name = (row.get("name") or "").strip()
        if not glottocode or not name:
            continue
        parsed.append(
            {
                "glottocode": glottocode,
                "iso639_3": (row.get("iso639P3code") or "").strip() or None,
                "name": name,
                "level": "language",
                "family_glottocode": (row.get("family_id") or "").strip() or None,
                "parent_glottocode": (row.get("parent_id") or "").strip() or None,
                "latitude": float(row["latitude"]) if row.get("latitude") else None,
                "longitude": float(row["longitude"]) if row.get("longitude") else None,
                "countries": [
                    value.strip()
                    for value in re.split(r"[;\s]+", row.get("country_ids") or "")
                    if value.strip()
                ],
                "catalogue_version": CATALOGUE_VERSION,
            }
        )
    if not parsed:
        raise ValueError("Glottolog archive contained no language records")
    return parsed


def seed() -> int:
    rows = fetch_languages()
    codes = [str(row["glottocode"]) for row in rows]
    with Session(engine) as session:
        for offset in range(0, len(rows), 500):
            statement = insert(Language).values(rows[offset : offset + 500])
            statement = statement.on_conflict_do_update(
                index_elements=[Language.glottocode],
                set_={
                    "iso639_3": statement.excluded.iso639_3,
                    "name": statement.excluded.name,
                    "level": statement.excluded.level,
                    "family_glottocode": statement.excluded.family_glottocode,
                    "parent_glottocode": statement.excluded.parent_glottocode,
                    "latitude": statement.excluded.latitude,
                    "longitude": statement.excluded.longitude,
                    "countries": statement.excluded.countries,
                    "catalogue_version": statement.excluded.catalogue_version,
                },
            )
            session.exec(statement)
        session.exec(delete(Language).where(Language.glottocode.not_in(codes)))
        session.commit()
    return len(rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info(
        "Seeded %s language records from Glottolog %s", seed(), CATALOGUE_VERSION
    )
