"""Seed the pilot interest taxonomy for US, RO, DE and FR.

Run from ``backend`` with ``python -m app.alembic.seeders.seed_interests``.

Rows are seeded as ``draft`` per technical spec §6.1: AI-authored role
descriptions stay provisional until a human review promotes them. Evidence
references stay empty until the research finding tables (T09) exist; no
Wikidata QIDs are guessed.
"""

import logging
import uuid

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session

from app.core.database import engine
from app.modules.interests.models import (
    InterestEntity,
    InterestRoleVersion,
    InterestTerm,
)

ID_NAMESPACE = uuid.UUID("7d94a0d3-3d2e-4e9f-b2a4-5d84a4de806c")
logger = logging.getLogger(__name__)


def _entity_id(slug: str) -> uuid.UUID:
    return uuid.uuid5(ID_NAMESPACE, f"entity:{slug}")


def _term_id(entity_slug: str, term: str, language_tag: str, country_code: str | None) -> uuid.UUID:
    return uuid.uuid5(
        ID_NAMESPACE, f"term:{entity_slug}:{term}:{language_tag}:{country_code or '-'}"
    )


def _role_id(entity_slug: str, country_code: str, version: int) -> uuid.UUID:
    return uuid.uuid5(ID_NAMESPACE, f"role:{entity_slug}:{country_code}:{version}")


# Each entity: slug, canonical name, description, terms, per-country roles.
# Terms are (term, language_tag, country_code, is_primary).
SEED: list[dict[str, object]] = [
    {
        "slug": "association-football",
        "canonical_name": "Association football (soccer)",
        "description": "Team sport known as soccer in the US and football elsewhere.",
        "terms": [
            ("soccer", "en", "US", True),
            ("football", "en", None, False),
            ("fotbal", "ro", "RO", True),
            ("fotbal", "ro", None, False),
            ("fußball", "de", "DE", True),
            ("football", "de", None, False),
            ("football", "fr", "FR", True),
            ("football", "fr", None, False),
        ],
        "roles": {
            "US": (
                "Growing mainstream sport behind the Big Four leagues; strong youth and suburban participation base.",
                "Youth leagues, school teams, MLS and NWSL matches, and World Cup viewing.",
                "Played widely by children and teens; watched by a narrower broadcast audience outside World Cup years.",
                "Year-round play in most climates; MLS season runs spring to fall; World Cup spikes every four years.",
                "Family spending on youth registration, gear and travel teams; club merchandise purchases.",
                "Community belonging, youth development and national pride during international tournaments.",
            ),
            "RO": (
                "Dominant national sport woven into everyday conversation and media.",
                "Liga 1 clubs, national team qualifiers, neighborhood pitches and sports bars.",
                "Played informally in parks and schools; watched widely across generations.",
                "August to May league season; national team fixtures and tournament summers.",
                "Match tickets, sports channel subscriptions, betting and match-day food and drink.",
                "Local club loyalty, national pride and socializing around matches.",
            ),
            "DE": (
                "Most popular sport and a central cultural institution.",
                "Bundesliga stadiums, public viewing events and neighborhood clubs.",
                "Played in thousands of local clubs across ages; weekly viewing is a shared ritual.",
                "August to May season; international tournaments create city-wide public viewing.",
                "Season tickets, club merchandise and public-viewing food and drink.",
                "Regional club identity, community and collective celebration.",
            ),
            "FR": (
                "Highly popular sport with strong youth and urban street football culture.",
                "Ligue 1 and national team matches, neighborhood pitches, five-a-side centers.",
                "Played informally and in clubs; the national team unites broad audiences.",
                "August to May season; Euro and World Cup summers create national gatherings.",
                "Match tickets, streaming and sports apparel.",
                "National pride, especially around the multi-ethnic national team, and local club community.",
            ),
        },
    },
    {
        "slug": "american-football",
        "canonical_name": "American football",
        "description": "US-major contact sport; the Super Bowl is a de facto national holiday.",
        "terms": [
            ("American football", "en", "US", True),
            ("football", "en", "US", False),
            ("football american", "ro", "RO", False),
            ("American Football", "de", "DE", False),
            ("football américain", "fr", "FR", False),
        ],
        "roles": {
            "US": (
                "Central sports and media event culture.",
                "NFL stadiums, college stadiums, home viewing parties and sports bars.",
                "Watched more than played; Super Bowl is a shared national occasion.",
                "September to February season ending with the Super Bowl.",
                "Tickets, team merchandise, game-day food and advertising-driven retail spikes.",
                "Regional team identity, social gathering and spectacle.",
            ),
        },
    },
    {
        "slug": "black-friday",
        "canonical_name": "Black Friday shopping",
        "description": "Post-Thanksgiving discount shopping day adopted internationally in varied forms.",
        "terms": [
            ("Black Friday", "en", "US", True),
            ("Black Friday", "en", None, False),
            ("Black Friday", "ro", "RO", True),
            ("Vinerea Neagra", "ro", None, False),
            ("Black Friday", "de", "DE", True),
            ("Black Friday", "fr", "FR", True),
        ],
        "roles": {
            "US": (
                "Anchor of the holiday retail season immediately after Thanksgiving.",
                "Big-box stores, malls and e-commerce sites.",
                "Broad mainstream participation across income levels.",
                "Day after Thanksgiving, late November; promotions now stretch across weeks.",
                "Discount-driven purchases of electronics, appliances and gifts; largest retail volume day.",
                "Deal-seeking, tradition and getting a head start on holiday gifts.",
            ),
            "RO": (
                "Imported shopping event popularized by local e-commerce retailers.",
                "Primarily online; some electronics retail chains participate.",
                "Mainly urban online shoppers hunting electronics and appliances.",
                "Mid-November period aligned with local retailer campaigns.",
                "Online discount purchases, particularly electronics and home goods.",
                "Opportunistic deal-seeking rather than holiday tradition.",
            ),
            "DE": (
                "Imported discount event layered over domestic traditions.",
                "Online retailers dominate; high streets participate partially.",
                "Online-savvy shoppers; less cultural weight than in the US.",
                "Late November, concurrent with pre-Christmas shopping.",
                "Discounted electronics, toys and gifts; competes with traditional Christmas markets.",
                "Deal-seeking during the general Christmas gift-buying season.",
            ),
            "FR": (
                "Imported online-focused discount event.",
                "Almost entirely online; French retail calendar centers on January sales instead.",
                "E-commerce shoppers, younger urban consumers.",
                "Late November; officially regulated January 'soldes' remain the main discount season.",
                "Online purchases of electronics and appliances.",
                "Deal-seeking; weaker cultural anchor than regulated January sales.",
            ),
        },
    },
    {
        "slug": "thanksgiving",
        "canonical_name": "Thanksgiving",
        "description": "US national holiday centered on family meals; no direct equivalent in target markets.",
        "terms": [
            ("Thanksgiving", "en", "US", True),
            ("Thanksgiving", "en", None, False),
            ("Ziua Recunostintei", "ro", None, False),
            ("Erntedankfest", "de", None, False),
        ],
        "roles": {
            "US": (
                "Major national family holiday and the busiest domestic travel period.",
                "Family homes; parades televised nationally.",
                "Nearly universal family gathering; retail adjacency starts the gift season.",
                "Fourth Thursday of November.",
                "Travel, grocery volume peaks and immediate holiday retail spillover.",
                "Family togetherness and gratitude expressed through shared meals.",
            ),
        },
    },
    {
        "slug": "christmas-markets",
        "canonical_name": "Christmas markets",
        "description": "Traditional outdoor Advent markets with food, drink and crafts.",
        "terms": [
            ("Christmas market", "en", None, False),
            ("Weihnachtsmarkt", "de", "DE", True),
            ("Christkindelsmarkt", "de", None, False),
            ("targ de Craciun", "ro", "RO", True),
            ("marché de Noël", "fr", "FR", True),
        ],
        "roles": {
            "DE": (
                "Core Advent tradition in towns and cities nationwide.",
                "Historic town squares with wooden stalls.",
                "All generations; evening social destination with colleagues and friends.",
                "Late November to Christmas Eve.",
                "Mulled wine, food, crafts and small gifts; significant local footfall.",
                "Seasonal atmosphere, nostalgia and communal sociability.",
            ),
            "RO": (
                "Growing urban tradition, strongest in larger cities.",
                "City-center squares, often around ice rinks.",
                "Families with children and young adults seeking winter atmosphere.",
                "December until Christmas or New Year.",
                "Food, warm drinks, rides and small gifts.",
                "Winter outing and holiday mood more than a shopping tradition.",
            ),
            "FR": (
                "Regional tradition, strongest in Alsace and eastern France.",
                "Town squares and cathedral settings.",
                "Families and tourists; regional identity in Alsace.",
                "Late November to Christmas.",
                "Crafts, food and regional specialties.",
                "Regional heritage, conviviality and gift browsing.",
            ),
            "US": (
                "Imported seasonal attraction in cities with German heritage or tourism focus.",
                "Parks and festival grounds modeled on German markets.",
                "A novelty outing rather than a tradition for most attendees.",
                "Late November to Christmas.",
                "Admission-linked entertainment, food and drink purchases.",
                "Curiosity, seasonal atmosphere and festive outings.",
            ),
        },
    },
    {
        "slug": "oktoberfest",
        "canonical_name": "Oktoberfest",
        "description": "Munich beer and folk festival, the model for beer festivals worldwide.",
        "terms": [
            ("Oktoberfest", "en", None, False),
            ("Oktoberfest", "de", "DE", True),
            ("Wiesn", "de", None, False),
            ("Oktoberfest", "ro", None, False),
            ("Oktoberfest", "fr", None, False),
        ],
        "roles": {
            "DE": (
                "National-celebrated Bavarian folk festival rooted in Munich.",
                "Theresienwiese fairground with beer tents and fair rides; regional copies nationwide.",
                "Broad local and tourist attendance in traditional attire.",
                "Mid-September to first weekend of October.",
                "Beer, food, rides and festival travel; major economic event.",
                "Bavarian identity, sociability and annual ritual.",
            ),
        },
    },
    {
        "slug": "martisor",
        "canonical_name": "Martisor",
        "description": "Romanian and Moldovan spring tradition of symbolic token giving on March 1.",
        "terms": [
            ("Martisor", "ro", "RO", True),
            ("Mărțișor", "ro", None, False),
            ("Martisor", "en", None, False),
        ],
        "roles": {
            "RO": (
                "Widespread spring tradition marking the start of the season.",
                "Gift-giving among family, friends and colleagues; street vendors sell tokens beforehand.",
                "Nearly universal; especially meaningful in families and schools.",
                "March 1, worn through early March.",
                "Small symbolic tokens and flowers; modest per-item spending with high volume.",
                "Affection, renewal and marking the arrival of spring.",
            ),
        },
    },
    {
        "slug": "home-coffee-culture",
        "canonical_name": "Home and café coffee culture",
        "description": "Everyday coffee consumption rituals spanning home brewing and café visits.",
        "terms": [
            ("coffee", "en", None, False),
            ("cafea", "ro", "RO", True),
            ("Kaffee", "de", "DE", True),
            ("café", "fr", "FR", True),
            ("coffee to go", "en", "US", False),
        ],
        "roles": {
            "US": (
                "Daily habit dominated by home brewing and on-the-go consumption.",
                "Home kitchens, office coffee, drive-throughs and chains.",
                "Nearly universal daily consumption.",
                "Year-round; seasonal peaks around holiday gifting and cold-drink seasons.",
                "Grocery coffee, subscription services and premium chain visits.",
                "Convenience, energy and routine; coffee as a productivity aid.",
            ),
            "RO": (
                "Strong social ritual centered on brewed coffee at home and in cafés.",
                "Home kitchens, neighborhood cafés; Turkish-style coffee persists as tradition.",
                "Daily habit plus social hospitality ritual for guests.",
                "Year-round.",
                "Grocery coffee, café visits and home espresso machines.",
                "Hospitality, socializing and daily pause; slower café culture.",
            ),
            "DE": (
                "Structured coffee-and-cake tradition alongside everyday filter coffee.",
                "Home kitchens, bakeries and Konditoreien.",
                "Universal daily consumption; weekend afternoon cake ritual.",
                "Year-round.",
                "Grocery coffee, café and bakery visits.",
                "Order, comfort and social ritual around Kaffee und Kuchen.",
            ),
            "FR": (
                "Café-society ritual around espresso and extended café sitting.",
                "Café terraces, bars and home espresso.",
                "Daily habit; café sitting is a social institution.",
                "Year-round; terrace season peaks in warm months.",
                "Café visits, home espresso and grocery coffee.",
                "Identity, social life and taking time; coffee as a pause, not fuel.",
            ),
        },
    },
]


def _entity_rows() -> list[dict[str, object]]:
    return [
        {
            "id": _entity_id(entity["slug"]),
            "canonical_name": entity["canonical_name"],
            "description": entity["description"],
        }
        for entity in SEED
    ]


def _term_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for entity in SEED:
        slug = entity["slug"]
        for term, language_tag, country_code, is_primary in entity["terms"]:  # type: ignore[union-attr]
            rows.append(
                {
                    "id": _term_id(slug, term, language_tag, country_code),
                    "entity_id": _entity_id(slug),
                    "term": term,
                    "language_tag": language_tag,
                    "country_code": country_code,
                    "is_primary": is_primary,
                }
            )
    return rows


def _role_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for entity in SEED:
        slug = entity["slug"]
        for country_code, attributes in entity["roles"].items():  # type: ignore[union-attr]
            (
                social_context,
                setting,
                participation,
                season,
                spend_context,
                motivation,
            ) = attributes
            rows.append(
                {
                    "id": _role_id(slug, country_code, 1),
                    "entity_id": _entity_id(slug),
                    "country_code": country_code,
                    "version": 1,
                    "status": "draft",
                    "social_context": social_context,
                    "setting": setting,
                    "participation": participation,
                    "season": season,
                    "spend_context": spend_context,
                    "motivation": motivation,
                    "evidence_ids": [],
                }
            )
    return rows


def seed() -> tuple[int, int, int]:
    entities = _entity_rows()
    terms = _term_rows()
    roles = _role_rows()

    with Session(engine) as session:
        statement = insert(InterestEntity).values(entities)
        statement = statement.on_conflict_do_update(
            constraint=InterestEntity.__tablename__ + "_pkey",
            set_={
                "canonical_name": statement.excluded.canonical_name,
                "description": statement.excluded.description,
            },
        )
        session.exec(statement)
        session.commit()

        statement = insert(InterestTerm).values(terms)
        statement = statement.on_conflict_do_update(
            constraint=InterestTerm.__tablename__ + "_pkey",
            set_={"is_primary": statement.excluded.is_primary},
        )
        session.exec(statement)
        session.commit()

        statement = insert(InterestRoleVersion).values(roles)
        statement = statement.on_conflict_do_update(
            constraint=InterestRoleVersion.__tablename__ + "_pkey",
            set_={
                "social_context": statement.excluded.social_context,
                "setting": statement.excluded.setting,
                "participation": statement.excluded.participation,
                "season": statement.excluded.season,
                "spend_context": statement.excluded.spend_context,
                "motivation": statement.excluded.motivation,
            },
        )
        session.exec(statement)
        session.commit()

    return len(entities), len(terms), len(roles)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    entity_count, term_count, role_count = seed()
    logger.info(
        "Seeded %s interest entities, %s terms and %s role versions",
        entity_count,
        term_count,
        role_count,
    )
