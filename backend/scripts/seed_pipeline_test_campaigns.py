# ruff: noqa: T201
"""Seed two source campaigns (EN/GB and RO/RO) to test the internationalization pipeline.

Idempotent (matched by campaign name inside the demo organization). Goes through the
real services in-process: CampaignService, ShortService (-> AssetService upload to
S3) and CampaignInternationalizationService.create. It never starts generation: no
/start, no outbox rows, no Taskiq jobs (the broker is not started here, so the
short-transcription enqueue fails silently and the transcript stays NULL).

Run from backend/ (inside the backend container):
    uv run python -m scripts.seed_pipeline_test_campaigns
"""

from __future__ import annotations

import asyncio
import datetime as dt
from pathlib import Path

from sqlmodel import Session, select
from starlette.datastructures import Headers
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.core.database import engine
from app.modules.campaign.enums import CampaignObjective
from app.modules.campaign.models import Campaign
from app.modules.campaign.schemas import CampaignCreate
from app.modules.campaign.service import CampaignService
from app.modules.campaign_internationalization.schemas import (
    CampaignInternationalizationCreate,
)
from app.modules.campaign_internationalization.service import (
    CampaignInternationalizationService,
)
from app.modules.organization.service import OrganizationService
from app.modules.product.models import Product
from app.modules.short.models import Short
from app.modules.short.service import ShortService
from app.modules.users.models import User

DEMO_EMAIL = "demo.nibiru@example.com"
PRODUCT_NAME = "Beach, Please! 2027"
REELS_DIR = Path(__file__).resolve().parent / "demo_assets" / "reels"

EN_TEXT = (
    "Beach, Please! is back at NIBIRU, 7–11 July 2027: five days of hip-hop on the "
    "Black Sea shore in Costinești, Romania. The line-up will be announced soon, "
    "and discounted tickets are already on beach-please.ro, from 189 EUR. "
    "#BeachPlease\n\nAges 14+. Line-up subject to change."
)
RO_TEXT = (
    "Beach, Please! se întoarce la NIBIRU, 7–11 iulie 2027: cinci zile de hip-hop "
    "pe malul Mării Negre, la Costinești, România. Line-up-ul se anunță în curând, "
    "iar biletele cu reducere sunt deja pe beach-please.ro, de la 189 EUR. "
    "#BeachPlease\n\nAcces de la 14 ani. Line-up-ul poate suferi modificări."
)

SCENARIOS = [
    {
        "name": "Beach, Please! 2027 — International Early Bird",
        "text": EN_TEXT,
        "country": "GB",
        "language": "stan1293",
        "targets": ["RO", "BG", "DE"],
        "reels": [
            ("beachplease_01_Dg2ruIWxJ1o.mp4", "Reel 01 — beachplease_01_Dg2ruIWxJ1o", "2027-06-01"),
            ("beachplease_02_Dg2ZdFjowsG.mp4", "Reel 02 — beachplease_02_Dg2ZdFjowsG", "2027-06-05"),
        ],
    },
    {
        "name": "Beach, Please! 2027 — lansare SUA",
        "text": RO_TEXT,
        "country": "RO",
        "language": "roma1327",
        "targets": ["US", "GB"],
        "reels": [
            ("beachplease_06_DgVTz5Xsm2J.mp4", "Reel 06 — beachplease_06_DgVTz5Xsm2J", "2027-06-01"),
            ("beachplease_09_DgSS1BBsF8r.mp4", "Reel 09 — beachplease_09_DgSS1BBsF8r", "2027-06-05"),
        ],
    },
]


async def _seed(session: Session) -> None:
    user = session.exec(select(User).where(User.email == DEMO_EMAIL)).one()
    org = OrganizationService(session).get_current_for_user(user)
    product = session.exec(
        select(Product).where(
            Product.organization_id == org.id, Product.name == PRODUCT_NAME
        )
    ).one()

    for sc in SCENARIOS:
        campaign = session.exec(
            select(Campaign).where(
                Campaign.organization_id == org.id,
                Campaign.name == sc["name"],
                Campaign.source_campaign_id.is_(None),  # type: ignore[union-attr]
            )
        ).first()
        if campaign is None:
            created = CampaignService(session).create(
                CampaignCreate(
                    name=sc["name"],
                    product_ids=[product.id],
                    original_text=sc["text"],
                    source_country_code=sc["country"],
                    source_language_code=sc["language"],
                    objective=CampaignObjective.TICKET_SALES,
                    asset_ids=[],
                ),
                org,
            )
            campaign_id = created.id
            print(f"created campaign {sc['name']}: {campaign_id}")
        else:
            campaign_id = campaign.id
            print(f"campaign exists {sc['name']}: {campaign_id}")

        existing = {
            s.name
            for s in session.exec(
                select(Short).where(Short.campaign_id == campaign_id)
            ).all()
        }
        for filename, short_name, day in sc["reels"]:
            if short_name in existing:
                print(f"  short exists: {short_name}")
                continue
            path = REELS_DIR / filename
            with path.open("rb") as handle:
                upload = StarletteUploadFile(
                    file=handle,
                    size=path.stat().st_size,
                    filename=filename,
                    headers=Headers({"content-type": "video/mp4"}),
                )
                short = await ShortService(session).create(
                    organization=org,
                    current_user=user,
                    campaign_id=campaign_id,
                    name=short_name,
                    date=dt.datetime.fromisoformat(f"{day}T12:00:00+03:00"),
                    file=upload,
                )
            print(f"  short {short.id} asset {short.asset_id} <- {filename}")

        child = session.exec(
            select(Campaign).where(Campaign.source_campaign_id == campaign_id)
        ).first()
        if child is None:
            intl = CampaignInternationalizationService(session).create(
                CampaignInternationalizationCreate(
                    source_campaign_id=campaign_id,
                    target_country_codes=sc["targets"],
                ),
                org,
            )
            print(f"  internationalization {intl.id} -> {intl.target_country_codes}")
        else:
            print(f"  internationalization exists: {child.id}")


def main() -> None:
    with Session(engine) as session:
        asyncio.run(_seed(session))


if __name__ == "__main__":
    main()
