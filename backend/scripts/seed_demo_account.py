"""Create (or refresh) the NIBIRU demo account used for judging.

The script talks to a running Outreacher API over HTTP, so every write goes
through the same validation, storage uploads, search indexing and knowledge
indexing as a real user. It is safe to re-run: existing records are found by
name and updated instead of duplicated.

Uses only the Python standard library (works with the macOS system Python 3.9):

    python3 backend/scripts/seed_demo_account.py
    python3 backend/scripts/seed_demo_account.py --api-url https://<backend>.up.railway.app

Optional files, read from ``backend/scripts/demo_assets/``:

- ``logo.*`` (png/jpg/svg/webp, here or in ``scripts/``) — brand logo; a single
  image in this folder is also used;
- any ``*.mp4`` here or in ``reels/`` — uploaded as shorts, spread over the
  campaigns (transcribed by the worker when ELEVENLABS_API_KEY is set);
- ``ghid-brand-nibiru.md`` — brand guide indexed for the RAG chat.

Credentials are kept in ``demo_assets/demo_account.json`` (git-ignored) so the
same login works on every environment the script is run against.

Data comes from the public nibiru.net site (December 2026). The app stores
prices in EUR, so official RON prices are converted at the BNR rate of
10.12.2026 and the RON amount is kept in each product description.
"""

from __future__ import annotations

import argparse
import datetime as dt
import http.cookiejar
import json
import logging
import mimetypes
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

logger = logging.getLogger("seed_demo_account")

SCRIPT_DIR = Path(__file__).resolve().parent
ASSETS_DIR = SCRIPT_DIR / "demo_assets"
CREDENTIALS_FILE = ASSETS_DIR / "demo_account.json"
SUMMARY_FILE = SCRIPT_DIR.parent.parent / "DEMO_ACCOUNT.md"
GUIDE_FILE = ASSETS_DIR / "ghid-brand-nibiru.md"

DEFAULT_EMAIL = "demo.nibiru@example.com"
FULL_NAME = "Echipa NIBIRU (demo)"

# --- Reference data (codes verified against the seeded taxonomies) ----------

RO = "roma1327"  # Romanian glottocode
EN = "stan1293"  # English

ORGANIZATION = {
    "name": "NIBIRU",
    "website": "https://nibiru.net",
    "industry_code": "9321",  # ISIC 9321 — Activities of amusement and theme parks
    "home_country_code": "RO",
    "primary_language_code": RO,
    "additional_language_codes": [EN],
}

# IAB taxonomy node ids are deterministic (uuid5) in seed_markets.py, so they are
# identical on every environment where the seeder ran.
MARKET_IDS = [
    "7430e5a8-d8b6-53f9-9329-bec70566301d",  # Theme and Amusement Parks
    "fa9a3fdb-94e3-5b52-9d02-d248627b9a18",  # Family Travel
    "fff393ae-633a-5e56-814a-40fe14422c78",  # Concerts
    "5209c860-c5ad-568d-8a7f-ca597e4d0216",  # Nightclubs
    "9f219fa4-9c4f-5d99-bf09-1ae1d2253b2e",  # Beach Travel
    "e8932f44-f069-56e7-ab5f-a7a079a31423",  # Comedy Events
]

PROFILE = {
    "description": (
        "NIBIRU este o stațiune de entertainment între Costinești și Tuzla: 74 de "
        "zile de concerte, festivaluri, spectacole, parc de distracții și peste 30 "
        "de restaurante, între 24 iunie și 5 septembrie 2027."
    ),
    "positioning": (
        "Un loc, mii de experiențe. Universul NIBIRU adună la mare familii, grupuri "
        "de prieteni și fani de festivaluri: Promenada accesibilă pentru toate "
        "vârstele, NIBIRU Arena pentru festivaluri cu artiști internaționali, "
        "Berăria NIBIRU, stand-up la The Fool și Hype Play pentru cei mici."
    ),
    "market_ids": MARKET_IDS,
}

# Colours and font are read from nibiru.net's stylesheet; the voice is inferred
# from the site's copy and should be confirmed with the client.
BRAND = {
    "voice": {
        "description": (
            "Cald, energic și incluziv: vorbim cu toată familia, de la copii la "
            "bunici, și cu grupurile de prieteni. Vocabular cosmic („universul "
            "NIBIRU”, planete, galaxie), propoziții scurte, invitații directe "
            "(„Alegi ce îți place”). Numele se scrie mereu cu majuscule: NIBIRU."
        ),
        "tags": ["cald", "energic", "pentru toate vârstele", "cosmic", "direct"],
    },
    "slang_level": "none",
    "colors": [
        {"hex": "#FFA0D1", "role": "primary"},
        {"hex": "#BCE7FF", "role": "secondary"},
        {"hex": "#C1A5FC", "role": "accent"},
        {"hex": "#000000", "role": "background"},
        {"hex": "#FFFFFF", "role": "text"},
    ],
    # Helvetica Now Display is a commercial font; licence status unknown.
    "fonts": [{"name": "Helvetica Now Display", "license_ok": False}],
    "visual_style": (
        "Fundal negru cu accente pastel: roz #FFA0D1, albastru #BCE7FF și mov "
        "#C1A5FC. Tematică cosmică — planete, univers. Fotografii de noapte cu "
        "lumini, scene, mulțimi și familii pe Promenadă. Colțuri rotunjite, "
        "tipografie sans-serif curată."
    ),
}

ICPS = [
    {
        "name": "Familii cu copii în vacanță pe litoral",
        "age_min": 30,
        "age_max": 45,
        "purchasing_power": "medium",
        "payer": "self",
        "group_types": ["family"],
        "motivations": [
            "O seară în care copiii și părinții au fiecare ce face",
            "Spectacole și activități incluse în accesul pe Promenadă",
            "Siguranță: zonă împrejmuită și monitorizată 24/7",
        ],
        "pain_points": [
            "Costul unei seri în familie pe litoral",
            "Ce faci seara cu copiii după plajă",
            "Parcare și aglomerație",
        ],
        "interests": [
            "vacanță la mare",
            "parcuri de distracții",
            "spectacole pentru copii",
            "restaurante",
        ],
        "platforms": ["facebook", "instagram", "tiktok"],
        "discovery_channels": ["social_media", "friends", "search"],
        "language_glottocodes": [RO],
    },
    {
        "name": "Tineri 18–30 pentru festivaluri la NIBIRU Arena",
        "age_min": 18,
        "age_max": 30,
        "purchasing_power": "low_medium",
        "payer": "self",
        "group_types": ["friends", "couple"],
        "motivations": [
            "Artiști internaționali la mare, în aceeași vară",
            "Nopți în NIBIRU Arena cu gașca",
            "Bilet blocat cu 10 RON și restul în rate",
        ],
        "pain_points": [
            "Buget limitat",
            "Cazare și transport până la Costinești",
            "Prețurile cresc pe măsură ce se apropie festivalul",
        ],
        "interests": [
            "festivaluri",
            "muzică live",
            "cluburi",
            "K-pop",
            "vacanță la mare",
        ],
        "platforms": ["tiktok", "instagram", "youtube"],
        "discovery_channels": ["social_media", "friends", "creators"],
        "language_glottocodes": [RO, EN],
    },
    {
        "name": "Nostalgici 30–50: anii '90, 2000 și rock",
        "age_min": 30,
        "age_max": 50,
        "purchasing_power": "medium",
        "payer": "self",
        "group_types": ["couple", "friends"],
        "motivations": [
            "Artiștii tinereții lor live (Stardust, Retrograde, Rock Days)",
            "O vacanță la mare cu concerte seara",
        ],
        "pain_points": [
            "Timp de concediu limitat",
            "Vor confort: acces ușor, locuri de stat, mâncare bună",
        ],
        "interests": ["muzica anilor '90", "rock românesc", "concerte", "city break"],
        "platforms": ["facebook", "instagram", "youtube"],
        "discovery_channels": ["social_media", "friends", "search"],
        "language_glottocodes": [RO],
    },
]

# Official RON prices from nibiru.net; the app stores EUR, so they are converted
# at the BNR reference rate of 10 December 2026.
RON_PER_EUR = 5.3497
ARENA = "NIBIRU Arena"
ADDRESS = "Stațiunea NIBIRU, între Costinești și Tuzla, județul Constanța, România"
REFUND_NOTE = "Biletele sunt nerambursabile."


def _price(ron: int) -> str:
    return f"{ron / RON_PER_EUR:.2f}"


def _festival(name: str, start: str, end: str, ron: int, lineup: str) -> dict[str, Any]:
    line = f"Line-up: {lineup}. " if lineup else ""
    return {
        "name": name,
        "description": (
            f"Festival la {ARENA}. {line}Preț oficial: {ron} RON (convertit în EUR "
            f"la cursul BNR din 10.12.2026); 10 RON acum, restul în rate lunare. "
            f"{REFUND_NOTE}"
        ),
        "price": _price(ron),
        "event_start": start,
        "event_end": end,
        "venue": ARENA,
        "venue_address": ADDRESS,
        "price_tiers": [],
    }


PRODUCTS = [
    {
        "name": "Promenada NIBIRU 2027 — bilet Any-Day",
        "description": (
            "Acces pe Promenada NIBIRU în orice zi din sezon, de la ora 17:00: "
            "spectacole live, concerte pe Center Stage de la 21:00, Muzeul "
            "Planetelor, proiecțiile imersive MINA și peste 30 de restaurante. "
            "Preț oficial: 15 lei/zi (convertit în EUR la cursul BNR din "
            "10.12.2026); prețul crește pe parcurs, până la 35 lei. Copiii până la "
            "5 ani intră gratuit."
        ),
        "price": _price(15),
        "event_start": "2027-06-24",
        "event_end": "2027-09-05",
        "venue": "Promenada NIBIRU",
        "venue_address": ADDRESS,
        "price_tiers": [],
    },
    _festival(
        "Galaxia Festival 2027", "2027-07-15", "2027-07-18", 539, "Becky G, Lucenzo"
    ),
    _festival("Nebula X Festival 2027", "2027-07-22", "2027-07-25", 199, ""),
    _festival(
        "Rock Days 2027",
        "2027-07-31",
        "2027-08-01",
        239,
        "Europe, Alternosfera, Bosquito, Cargo, IRIS, Phoenix, Vița de Vie",
    ),
    _festival("K-Pop Days 2027", "2027-08-06", "2027-08-08", 439, ""),
    _festival(
        "Stardust 2027",
        "2027-08-13",
        "2027-08-15",
        239,
        "2 Unlimited, ATC, C-Block, Haddaway, Nana",
    ),
    _festival("Retrograde 2027", "2027-08-27", "2027-08-29", 469, "Robin Thicke"),
    # Beach, Please! takes place at NIBIRU but sells on its own site, in EUR.
    {
        "name": "Beach, Please! 2027",
        "description": (
            # Verified on beach-please.ro (JSON-LD + page data) on 2026-12-13;
            # see docs/reports/2026-12-13-research-data-audit.md, Annex A.
            "Festivalul hip-hop Beach, Please! la NIBIRU, Costinești, 7–11 iulie "
            "2027, pe malul Mării Negre. Line-up 2027 anunțat: Lil Uzi Vert, Yeat, "
            "Swae Lee, Trippie Redd, Ken Carson; încă 3 artiști vor fi anunțați în "
            "curând. Line-up-ul poate suferi modificări. Bilete doar pe "
            "tickets.beach-please.ro (și bilete.beach-please.ro), în EUR: General "
            "Access 5 zile 189 EUR (redus de la 229 EUR), GA Plus 199 EUR, VIP 299 "
            "EUR (sold out), Golden Circle 349 EUR, Ultra VIP 429 EUR, Ultra VIP + "
            "Golden Circle 559 EUR (prețuri verificate pe beach-please.ro la 13 "
            "decembrie 2026). Accesul este interzis sub 14 ani; tinerii sub 15 ani "
            "intră doar însoțiți de un părinte sau tutore cu bilet valid."
        ),
        "price": "189",
        "event_start": "2027-07-07",
        "event_end": "2027-07-11",
        "venue": "NIBIRU, Costinești",
        "venue_address": ADDRESS,
        "price_tiers": [],
    },
]

AGE_RULE = (
    "Copiii sub 15 ani intră doar însoțiți de un părinte sau de un adult cu procură "
    "notarială; 15–18 ani cu acord parental."
)

CAMPAIGNS = [
    {
        "name": "Galaxia Festival 2027 — bilete în rate",
        "product": "Galaxia Festival 2027",
        "objective": "ticket_sales",
        "original_text": (
            "Galaxia Festival revine la NIBIRU Arena, 15–18 iulie 2027, cu Becky G "
            "și Lucenzo. Blochezi prețul cu 10 RON acum și plătești restul în rate "
            f"lunare. Bilete pe nibiru.net.\n\n{AGE_RULE}"
        ),
    },
    {
        "name": "Serile în familie pe Promenada NIBIRU",
        "product": "Promenada NIBIRU 2027 — bilet Any-Day",
        "objective": "awareness",
        "original_text": (
            "De la 17:00, spectacole live și acrobați pe Promenadă. De la 21:00, "
            "concerte pe Center Stage. Între ele: Muzeul Planetelor, Hype Play — "
            "loc de joacă de 3.500 mp — și peste 30 de restaurante. Copiii până la "
            "5 ani intră gratuit. NIBIRU, între Costinești și Tuzla, 24 iunie – 5 "
            "septembrie 2027."
        ),
    },
    {
        "name": "Promenada Any-Day — presale 2027",
        "product": "Promenada NIBIRU 2027 — bilet Any-Day",
        "objective": "presale",
        "original_text": (
            "Prinde acum biletul Any-Day pentru Promenada NIBIRU: 15 lei/zi și îl "
            "folosești în orice zi din sezon. Prețul crește pe parcurs, așa că cine "
            "cumpără din timp plătește mai puțin. 74 de zile, peste 150 de "
            "evenimente, 24 iunie – 5 septembrie 2027. Bilete pe nibiru.net."
        ),
    },
    {
        "name": "Stardust 2027 — anii '90 la NIBIRU",
        "product": "Stardust 2027",
        "objective": "ticket_sales",
        "original_text": (
            "2 Unlimited, ATC, C-Block, Haddaway și Nana pe aceeași scenă. Stardust, "
            "13–15 august 2027, la NIBIRU Arena. 10 RON acum, restul în rate. "
            f"Bilete pe nibiru.net.\n\n{AGE_RULE}"
        ),
    },
    {
        "name": "Beach, Please! 2027 la NIBIRU",
        "product": "Beach, Please! 2027",
        "objective": "ticket_sales",
        # The reels in demo_assets/reels/ are Beach, Please! videos: they become
        # this campaign's shorts.
        "reels": True,
        "original_text": (
            "Beach, Please! se întoarce la NIBIRU, 7–11 iulie 2027: o săptămână de "
            "hip-hop pe malul Mării Negre, la Costinești. Line-up-ul se anunță în "
            "curând, iar biletele cu reducere sunt deja pe beach-please.ro, de la "
            "189 EUR. #BeachPlease\n\nAcces de la 14 ani. Line-up-ul poate suferi "
            "modificări."
        ),
    },
]

# Official accounts linked from nibiru.net; handles differ per platform.
CREATORS = [("instagram", "nibiru.universe"), ("tiktok", "nibiru")]

RESEARCH_QUERY = "Nibiru stațiune Costinești"

CHAT_THREAD_TITLE = "Demo: întrebări despre NIBIRU"
CHAT_QUESTIONS = [
    "Care este politica de vârstă pentru minori la NIBIRU?",
    "Ce include accesul pe Promenada NIBIRU și de la ce oră se deschide?",
]


# --- HTTP helpers -------------------------------------------------------------


class ApiError(RuntimeError):
    def __init__(self, status: int, body: str, method: str, path: str) -> None:
        super().__init__(f"{method} {path} -> HTTP {status}: {body[:500]}")
        self.status = status


class Api:
    def __init__(self, base_url: str) -> None:
        self.base = base_url.rstrip("/") + "/api/v1"
        # The API authenticates with an HttpOnly session cookie set at login.
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        form: dict[str, str] | None = None,
        multipart: tuple[list[tuple[str, str]], list[tuple[str, Path]]] | None = None,
        query: dict[str, str] | None = None,
        timeout: float = 120,
    ) -> Any:
        url = self.base + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        headers = {"Accept": "application/json"}
        data: bytes | None = None
        if json_body is not None:
            data = json.dumps(json_body).encode()
            headers["Content-Type"] = "application/json"
        elif form is not None:
            data = urllib.parse.urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif multipart is not None:
            data, content_type = _encode_multipart(*multipart)
            headers["Content-Type"] = content_type
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise ApiError(exc.code, exc.read().decode(errors="replace"), method, path)
        if not raw:
            return None
        return json.loads(raw)

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> Any:
        return self.request("POST", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> Any:
        return self.request("PATCH", path, **kwargs)


def _encode_multipart(
    fields: list[tuple[str, str]], files: list[tuple[str, Path]]
) -> tuple[bytes, str]:
    boundary = f"----outreacher{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for name, value in fields:
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
            + value.encode()
            + b"\r\n"
        )
    for name, path in files:
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix.lower() in {".md", ".markdown"}:
            mime = "text/markdown"
        parts.append(
            (
                f"--{boundary}\r\nContent-Disposition: form-data; "
                f'name="{name}"; filename="{path.name}"\r\n'
                f"Content-Type: {mime}\r\n\r\n"
            ).encode()
            + path.read_bytes()
            + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _by_name(
    items: list[dict[str, Any]], name: str, key: str = "name"
) -> dict[str, Any] | None:
    return next((item for item in items if item.get(key) == name), None)


def _data(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict) and "data" in payload:
        return list(payload["data"])
    return list(payload or [])


# --- Steps ----------------------------------------------------------------------


def load_credentials(email: str, password: str | None) -> dict[str, str]:
    stored: dict[str, str] = {}
    if CREDENTIALS_FILE.exists():
        stored = json.loads(CREDENTIALS_FILE.read_text())
    if password is None and stored.get("email") == email:
        password = stored.get("password")
    if password is None:
        password = f"Nibiru-{secrets.randbelow(9000) + 1000}-{secrets.token_hex(3)}"
    credentials = {"email": email, "password": password}
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    CREDENTIALS_FILE.write_text(json.dumps(credentials, indent=2) + "\n")
    return credentials


def ensure_user(api: Api, email: str, password: str) -> None:
    def login() -> None:
        api.post("/login/access-token", form={"username": email, "password": password})

    try:
        login()
        logger.info("✓ Signed in as existing demo user")
    except ApiError as exc:
        if exc.status not in (400, 401, 404):
            raise
        api.post(
            "/users/signup",
            json_body={"email": email, "password": password, "full_name": FULL_NAME},
        )
        login()
        logger.info("✓ Created demo user")


def ensure_organization(api: Api) -> str:
    existing = _by_name(_data(api.get("/organizations/")), ORGANIZATION["name"])
    if existing:
        api.patch(f"/organizations/{existing['id']}", json_body=ORGANIZATION)
        logger.info("✓ Organization updated: %s", ORGANIZATION["name"])
        return str(existing["id"])
    created = api.post("/organizations/", json_body=ORGANIZATION)
    logger.info("✓ Organization created: %s", ORGANIZATION["name"])
    return str(created["id"])


def ensure_profile(api: Api, org_id: str) -> None:
    try:
        api.get(f"/organizations/{org_id}/profile")
    except ApiError as exc:
        if exc.status != 404:
            raise
        api.post(f"/organizations/{org_id}/profile", json_body=PROFILE)
        logger.info("✓ Organization profile created")
        return
    api.patch(f"/organizations/{org_id}/profile", json_body=PROFILE)
    logger.info("✓ Organization profile updated")


def _find_logo() -> Path | None:
    """A file named logo.* wins; otherwise the only image in demo_assets/."""
    images = [
        path
        for folder in (ASSETS_DIR, SCRIPT_DIR)
        for path in sorted(folder.iterdir())
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".svg", ".webp"}
    ]
    named = [path for path in images if path.stem.lower().startswith("logo")]
    if named:
        return named[0]
    in_assets = [path for path in images if path.parent == ASSETS_DIR]
    return in_assets[0] if len(in_assets) == 1 else None


def ensure_brand(api: Api, org_id: str) -> None:
    logo = _find_logo()
    guide = GUIDE_FILE if GUIDE_FILE.exists() else None
    try:
        brand = api.get(f"/brands/organization/{org_id}")
    except ApiError as exc:
        if exc.status != 404:
            raise
        files: list[tuple[str, Path]] = []
        if logo:
            files.append(("logo_files", logo))
        if guide:
            files.append(("brand_guide_file", guide))
        payload = dict(BRAND, organization_id=org_id)
        api.post(
            "/brands/",
            multipart=([("brand", json.dumps(payload))], files),
            timeout=300,
        )
        logger.info("✓ Brand created (logo: %s, guide: %s)", bool(logo), bool(guide))
        return

    files = []
    if logo and not brand.get("logo_asset_ids"):
        files.append(("logo_files", logo))
    if guide and not brand.get("brand_guide_asset_id"):
        files.append(("brand_guide_file", guide))
    api.patch(
        f"/brands/{brand['id']}",
        multipart=([("brand", json.dumps(BRAND))], files),
        timeout=300,
    )
    logger.info("✓ Brand updated (new files: %s)", [path.name for _, path in files])
    if not logo and not brand.get("logo_asset_ids"):
        logger.warning("! No logo.* found in %s — brand has no logo yet", ASSETS_DIR)


def ensure_icps(api: Api, org_id: str) -> None:
    existing = _data(api.get("/icps/", query={"organization_id": org_id}))
    for icp in ICPS:
        match = _by_name(existing, icp["name"])
        if match:
            api.patch(f"/icps/{match['id']}", json_body=icp)
        else:
            api.post("/icps/", json_body=dict(icp, organization_id=org_id))
        logger.info("✓ ICP: %s", icp["name"])


def ensure_products(api: Api) -> dict[str, str]:
    existing = _data(api.get("/products/"))
    ids: dict[str, str] = {}
    for product in PRODUCTS:
        payload = dict(product)
        match = _by_name(existing, product["name"])
        if match:
            saved = api.patch(f"/products/{match['id']}", json_body=payload)
        else:
            saved = api.post("/products/", json_body=payload)
        ids[product["name"]] = str(saved["id"])
        logger.info("✓ Product: %s", product["name"])
    return ids


def ensure_campaigns(api: Api, product_ids: dict[str, str]) -> dict[str, str]:
    existing = _data(api.get("/campaigns/"))
    ids: dict[str, str] = {}
    for campaign in CAMPAIGNS:
        payload = {
            "name": campaign["name"],
            "product_ids": [product_ids[campaign["product"]]],
            "original_text": campaign["original_text"],
            "source_country_code": "RO",
            "source_language_code": RO,
            "objective": campaign["objective"],
        }
        match = _by_name(existing, campaign["name"])
        if match is None:
            saved = api.post("/campaigns/", json_body=dict(payload, asset_ids=[]))
            logger.info("✓ Campaign created: %s", campaign["name"])
        else:
            current = match.get("current_input") or {}
            changes: dict[str, Any] = {}
            if list(match.get("product_ids") or []) != payload["product_ids"]:
                changes["product_ids"] = payload["product_ids"]
            for key in (
                "original_text",
                "source_country_code",
                "source_language_code",
                "objective",
            ):
                if str(current.get(key)) != str(payload[key]):
                    changes[key] = payload[key]
            saved = match
            if changes:
                saved = api.patch(f"/campaigns/{match['id']}", json_body=changes)
            logger.info("✓ Campaign up to date: %s", campaign["name"])
        ids[campaign["name"]] = str(saved["id"])
    return ids


# Posting plan for the reels: one every 4 days from 1 June 2027, ending on the
# festival's first day. Noon local time so the day never shifts across zones.
REEL_FIRST_DAY = dt.date(2027, 6, 1)
REEL_EVERY_DAYS = 4


def _reel_date(index: int) -> str:
    day = REEL_FIRST_DAY + dt.timedelta(days=index * REEL_EVERY_DAYS)
    return f"{day.isoformat()}T12:00:00+03:00"


def ensure_shorts(api: Api, campaign_ids: list[str]) -> None:
    """Upload every reel as a dated short, spread round-robin over the campaigns.

    The date is what puts the reel on the campaign calendar; a reel uploaded
    earlier with another date is moved with PATCH.
    """
    videos = sorted({*ASSETS_DIR.glob("*.mp4"), *(ASSETS_DIR / "reels").glob("*.mp4")})
    if not videos:
        logger.warning(
            "! No .mp4 in %s or its reels/ folder — skipping shorts", ASSETS_DIR
        )
        return
    existing = {
        campaign_id: {
            short.get("name"): short
            for short in _data(api.get("/shorts/", query={"campaign_id": campaign_id}))
        }
        for campaign_id in campaign_ids
    }
    for index, video in enumerate(videos):
        campaign_id = campaign_ids[index % len(campaign_ids)]
        name = f"Reel {index + 1:02d} — {video.stem}"
        date = _reel_date(index)
        short = existing[campaign_id].get(name)
        if short:
            if str(short.get("date", ""))[:10] == date[:10]:
                logger.info("✓ Short already uploaded: %s (%s)", name, date[:10])
            else:
                api.patch(f"/shorts/{short['id']}", json_body={"date": date})
                logger.info("✓ Short moved to %s: %s", date[:10], name)
            continue
        try:
            api.post(
                "/shorts/",
                multipart=(
                    [("campaign_id", campaign_id), ("name", name), ("date", date)],
                    [("file", video)],
                ),
                timeout=600,
            )
            logger.info("✓ Short uploaded for %s: %s", date[:10], name)
        except ApiError as exc:
            logger.warning("! Could not upload %s: %s", name, exc)


def ensure_creators(api: Api, org_id: str, creators: list[tuple[str, str]]) -> None:
    """Save the real public profile the live search returns per (platform, handle).

    Only exact handle matches on the given platform are kept, so look-alike
    accounts (or a different owner of the same handle elsewhere) are skipped.
    """
    existing = {
        (creator.get("platform"), creator.get("username", "").lower())
        for creator in _data(api.get("/creators/", query={"organization_id": org_id}))
    }
    for platform, handle in creators:
        if (platform, handle.lower()) in existing:
            logger.info("✓ Creator already saved: @%s (%s)", handle, platform)
            continue
        try:
            results = api.get("/creators/search/", query={"q": handle}, timeout=90)
        except ApiError as exc:
            logger.warning("! Creator search failed for @%s: %s", handle, exc)
            continue
        profile = next(
            (
                item
                for item in results.get(platform) or []
                if str(item.get("username", "")).lower() == handle.lower()
            ),
            None,
        )
        if profile is None:
            logger.warning("! No exact %s profile found for @%s", platform, handle)
            continue
        try:
            api.post("/creators/", json_body=dict(profile, organization_id=org_id))
            logger.info("✓ Creator saved from live search: @%s (%s)", handle, platform)
        except ApiError as exc:
            logger.warning("! Could not save @%s (%s): %s", handle, platform, exc)


def refresh_knowledge(api: Api, org_id: str) -> None:
    try:
        api.post(f"/organizations/{org_id}/knowledge/refresh", timeout=600)
        logger.info("✓ Organization knowledge index refreshed")
    except ApiError as exc:
        logger.warning("! Knowledge refresh failed: %s", exc)


def reindex_search(api: Api) -> None:
    try:
        api.post("/search/reindex")
        logger.info("✓ Search index rebuilt")
    except ApiError as exc:
        logger.warning("! Search reindex failed: %s", exc)


def run_research(api: Api, org_id: str) -> None:
    try:
        api.post(
            "/research/wikipedia/search",
            json_body={
                "organization_id": org_id,
                "query": RESEARCH_QUERY,
                "language_tag": "ro",
                "limit": 5,
            },
            timeout=120,
        )
        logger.info("✓ Wikipedia research sources saved")
    except ApiError as exc:
        logger.warning("! Wikipedia research failed: %s", exc)


def seed_chat(api: Api) -> None:
    threads = _data(api.get("/chat/threads"))
    thread = _by_name(threads, CHAT_THREAD_TITLE, key="title")
    if thread is None:
        thread = api.post("/chat/threads", json_body={"title": CHAT_THREAD_TITLE})
    detail = api.get(f"/chat/threads/{thread['id']}")
    answered = {
        message.get("content")
        for message in detail.get("messages", [])
        if message.get("role") == "user"
    }
    for question in CHAT_QUESTIONS:
        if question in answered:
            logger.info("✓ Chat already has: %s", question)
            continue
        try:
            api.post(
                f"/chat/threads/{thread['id']}/messages",
                json_body={"content": question, "auto_refresh_knowledge": True},
                timeout=300,
            )
            logger.info("✓ Chat answered: %s", question)
        except ApiError as exc:
            logger.warning("! Chat message failed: %s", exc)


def write_summary(api_url: str, credentials: dict[str, str]) -> None:
    email, password = credentials["email"], credentials["password"]
    products = "\n".join(f"  - {product['name']}" for product in PRODUCTS)
    campaigns = "\n".join(f"  - {campaign['name']}" for campaign in CAMPAIGNS)
    icps = "\n".join(f"  - {icp['name']}" for icp in ICPS)
    SUMMARY_FILE.write_text(
        f"""# Cont demo Outreacher — NIBIRU

Generat de `backend/scripts/seed_demo_account.py`. Nu face commit acestui fișier
dacă repo-ul e public (conține parola contului demo).

| | |
|---|---|
| API | {api_url} |
| Email | `{email}` |
| Parolă | `{password}` |

## Ce conține contul

Toate datele vin de pe nibiru.net (decembrie 2026).

- **Organizație:** NIBIRU — stațiune de entertainment între Costinești și Tuzla
  (RO, română + engleză), sezon 24 iunie – 5 septembrie 2027, cu profil și 6 piețe
  țintă.
- **Brand:** voce, culori și font din site-ul oficial, stil vizual, logo oficial
  și un ghid de brand Markdown (program, acces, politica de vârstă, festivaluri),
  indexat pentru chat-ul RAG.
- **ICP-uri:**
{icps}
- **Produse** (prețuri oficiale în lei, convertite în EUR la cursul BNR din
  10.12.2026, cu prețul în lei în descriere):
{products}
- **Campanii:**
{campaigns}
- **Influenceri:** conturile oficiale Instagram @nibiru.universe și TikTok @nibiru,
  salvate din căutarea live.
- **Chat RAG:** un fir „{CHAT_THREAD_TITLE}” cu răspunsuri citate din profil și
  din ghidul de brand (cere `OPENAI_API_KEY` real).
- **Short-uri:** reel-urile Beach, Please! din `backend/scripts/demo_assets/reels/`,
  atașate campaniei „Beach, Please! 2027 la NIBIRU” (transcrierea cere
  `ELEVENLABS_API_KEY` real).

## Atenție

- Vocea brandului și regulile de comunicare din ghid sunt deduse din site, nu
  confirmate de client.
- Aplicația stochează prețurile doar în EUR; prețurile oficiale sunt în lei.
- Calendarul campaniei (pasul 3 din wizard) nu se salvează încă.
"""
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--email", default=DEFAULT_EMAIL)
    parser.add_argument("--password", default=None)
    parser.add_argument(
        "--creator",
        action="append",
        default=None,
        help="platform:handle to save via live search, e.g. tiktok:nibiru (repeatable).",
    )
    parser.add_argument("--skip-chat", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    credentials = load_credentials(args.email, args.password)
    api = Api(args.api_url)
    ensure_user(api, credentials["email"], credentials["password"])
    org_id = ensure_organization(api)
    ensure_profile(api, org_id)
    ensure_brand(api, org_id)
    ensure_icps(api, org_id)
    product_ids = ensure_products(api)
    campaign_ids = ensure_campaigns(api, product_ids)
    ensure_shorts(
        api,
        [campaign_ids[c["name"]] for c in CAMPAIGNS if c.get("reels")]
        or [campaign_ids[c["name"]] for c in CAMPAIGNS],
    )
    # creators = (
    #     [tuple(item.split(":", 1)) for item in args.creator]
    #     if args.creator
    #     else CREATORS
    # )
    # ensure_creators(api, org_id, creators)  # type: ignore[arg-type]
    run_research(api, org_id)
    reindex_search(api)
    refresh_knowledge(api, org_id)
    if not args.skip_chat:
        seed_chat(api)
    write_summary(args.api_url, credentials)
    status = api.get("/onboarding/status")
    logger.info("Onboarding complete: %s", status.get("is_complete"))
    logger.info("Credentials and feature summary: %s", SUMMARY_FILE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
