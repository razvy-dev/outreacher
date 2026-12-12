"""Import the English ISIC Revision 5 structure from the official UNSD CSV.

Run from ``backend`` with ``python -m app.alembic.seeders.seed_industries``.
"""

import csv
import io
import logging
import re
from urllib.request import Request, urlopen

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session

from app.core.database import engine
from app.modules.industry.models import Industry

SOURCE_URL = (
    "https://unstats.un.org/unsd/classifications/Econ/Download/In%20Text/"
    "ISIC_Rev_5_english_structure.csv"
)
CODE_RE = re.compile(r"^(?:[A-V]|\d{2,4})$")
LEVELS = {1: "section", 2: "division", 3: "group", 4: "class"}
logger = logging.getLogger(__name__)


def _column(headers: list[str], names: tuple[str, ...]) -> str | None:
    normalized = {
        header.strip().casefold().replace("_", " "): header for header in headers
    }
    for name in names:
        if name in normalized:
            return normalized[name]
    return None


def parse_taxonomy(csv_text: str) -> list[dict[str, str | int | None]]:
    reader = csv.DictReader(io.StringIO(csv_text))
    if not reader.fieldnames:
        raise ValueError("UNSD CSV has no header row")

    code_column = _column(
        reader.fieldnames,
        ("code", "class code", "isic code", "isic rev 5 code"),
    )
    label_column = _column(
        reader.fieldnames,
        ("title", "label", "description", "class title", "name", "isic rev 5 title"),
    )
    if code_column is None or label_column is None:
        raise ValueError(f"Unsupported UNSD CSV columns: {reader.fieldnames}")

    parent_column = _column(reader.fieldnames, ("parent", "parent code", "parentcode"))
    parsed: list[dict[str, str | int | None]] = []
    current_section: str | None = None
    for row in reader:
        code = (row.get(code_column) or "").strip()
        label = (row.get(label_column) or "").strip()
        if not code or not label or not CODE_RE.fullmatch(code):
            continue
        if code.isalpha():
            level = 1
            current_section = code
        else:
            level = len(code)
        if level not in LEVELS:
            raise ValueError(f"Unexpected ISIC code depth for {code!r}")
        parent = (row.get(parent_column) or "").strip() if parent_column else ""
        if not parent:
            if level == 2:
                parent = current_section or ""
            elif level > 2:
                parent = code[:-1]
        parsed.append(
            {
                "code": code,
                "label": label,
                "level": LEVELS[level],
                "parent_code": parent or None,
                "revision": 5,
                "language": "en",
            }
        )

    codes = {str(item["code"]) for item in parsed}
    if not parsed:
        raise ValueError("UNSD CSV contained no recognizable ISIC entries")
    for item in parsed:
        parent = item["parent_code"]
        if parent is not None and parent not in codes:
            raise ValueError(f"Missing parent {parent!r} for industry {item['code']!r}")
    return parsed


def seed() -> int:
    request = Request(
        SOURCE_URL, headers={"User-Agent": "Outreacher industry taxonomy importer"}
    )
    with urlopen(request, timeout=30) as response:
        csv_bytes = response.read()
    try:
        csv_text = csv_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        # UNSD's published CSV contains legacy Windows-1252 punctuation.
        csv_text = csv_bytes.decode("cp1252").lstrip("\ufeff")
    rows = parse_taxonomy(csv_text)

    with Session(engine) as session:
        statement = insert(Industry).values(rows)
        statement = statement.on_conflict_do_update(
            index_elements=[Industry.code],
            set_={
                "label": statement.excluded.label,
                "level": statement.excluded.level,
                "parent_code": statement.excluded.parent_code,
                "revision": statement.excluded.revision,
                "language": statement.excluded.language,
            },
        )
        session.exec(statement)
        session.commit()
    return len(rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("Seeded %s ISIC Rev. 5 industry nodes from UNSD", seed())
