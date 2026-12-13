"""Create (or refresh) the NIBIRU demo account in Outreacher.

Puts what we found on the web about NIBIRU (the entertainment resort between
Costinești and Tuzla, nibiru.net) into the account:

- organization, profile and markets;
- brand with the official logo and a Markdown brand guide;
- ICPs;
- the 2027 products (Promenada passes and the NIBIRU Arena festivals);
- four campaigns;
- the five official TikToks most likely to give the best result after our
  localization campaign run.

It then rebuilds the organization knowledge index, which generates the
embeddings, and verifies the account.

Runs with the standard library only (macOS system Python 3.9). By default it
targets production:

    python3 backend/scripts/seed_nibiru.py --email <email> --password <password>
    python3 backend/scripts/seed_nibiru.py --api-url http://localhost:8000

After the first run the credentials are stored in
``demo_assets/nibiru/demo_account.json``, which is git-ignored. Reels are listed
and downloaded with ``yt-dlp`` (pass ``--yt-dlp PATH``). Candidate metrics and
the selection are cached in ``demo_assets/nibiru/reels/selection.json``; the
MP4s are git-ignored. ``--refresh-reels`` lists the account again.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

import demo_seed_lib as lib

SCRIPT_DIR = Path(__file__).resolve().parent
ASSETS = SCRIPT_DIR / "demo_assets" / "nibiru"
REELS_DIR = ASSETS / "reels"
SELECTION_FILE = REELS_DIR / "selection.json"
GUIDE_FILE = ASSETS / "ghid-brand-nibiru.md"
LOGO_FILE = ASSETS / "logo.png"
LOGO_URL = "https://nibiru.net/media/logouri%20site-01.png"
SUMMARY_FILE = SCRIPT_DIR.parent.parent / "DEMO_ACCOUNT_NIBIRU.md"

FULL_NAME = "Echipa NIBIRU (demo)"
RO, EN = "roma1327", "stan1293"

# Official prices are in RON; the app stores EUR (ECB reference rate, 11.12.2026).
RON_PER_EUR = 5.3491
ARENA = "NIBIRU Arena"
ADDRESS = (
    "Stațiunea NIBIRU, între Costinești și Tuzla (DN39), județul Constanța, România"
)


def eur(ron: float) -> str:
    return f"{ron / RON_PER_EUR:.2f}"


ORGANIZATION: dict[str, Any] = {
    "name": "NIBIRU",
    "website": "https://nibiru.net",
    "industry_code": "9321",  # ISIC 9321 — Activities of amusement parks and theme parks
    "home_country_code": "RO",
    "primary_language_code": RO,
    "additional_language_codes": [EN],
}

PROFILE: dict[str, Any] = {
    "description": (
        "NIBIRU este stațiunea de entertainment dintre Costinești și Tuzla. Organizatorul o descrie drept „cea "
        "mai mare destinație de distracție din Europa”. Al doilea sezon ține între 24 iunie și 5 "
        "septembrie 2027: 74 de zile și peste 150 de evenimente. Oferta cuprinde Promenada (spectacole, "
        "Center Stage, Muzeul Planetelor, MINA, peste 30 de restaurante), festivalurile de la NIBIRU Arena "
        "și Berăria NIBIRU. În primul sezon, 2026, organizatorul a raportat peste 2 milioane de vizitatori."
    ),
    "positioning": (
        "„Un loc. Mii de experiențe.” NIBIRU răspunde la întrebarea „ce facem seara la mare?” "
        "pentru adolescenți, prieteni, cupluri și familii. Prețurile sunt accesibile: Promenada costă de la "
        "10 lei, iar biletele la festivaluri se blochează cu 10 lei și se plătesc în rate. Zona e "
        "împrejmuită și monitorizată 24/7, cu artiști în fiecare zi. Operator: Live Events Operations S.R.L."
    ),
    # IAB audience taxonomy nodes (deterministic ids from seed_markets.py).
    "market_ids": [
        "7430e5a8-d8b6-53f9-9329-bec70566301d",  # Theme and Amusement Parks
        "fa9a3fdb-94e3-5b52-9d02-d248627b9a18",  # Family Travel
        "fff393ae-633a-5e56-814a-40fe14422c78",  # Concerts
        "5209c860-c5ad-568d-8a7f-ca597e4d0216",  # Nightclubs
        "9f219fa4-9c4f-5d99-bf09-1ae1d2253b2e",  # Beach Travel
        "e8932f44-f069-56e7-ab5f-a7a079a31423",  # Comedy Events
    ],
}

BRAND: dict[str, Any] = {
    "voice": {
        "description": (
            "Informal, jucăuș și incluziv: meme-uri, umor și persoana a II-a, cu un vocabular cosmic "
            "(„universul NIBIRU”, planete, galaxie). Vorbim cu toate generațiile deodată. Numele se scrie "
            "mereu NIBIRU. Exemple: „Vara se trăiește împreună.” „Un loc. Mii de experiențe.” „Prinde "
            "cel mai bun preț!”"
        ),
        "tags": ["jucăuș", "energic", "pentru toate vârstele", "cosmic", "direct"],
    },
    "slang_level": "moderate",
    "colors": [
        {"hex": "#FFA0D1", "role": "primary"},
        {"hex": "#BCE7FF", "role": "secondary"},
        {"hex": "#C1A5FC", "role": "accent"},
        {"hex": "#000000", "role": "background"},
        {"hex": "#FFFFFF", "role": "text"},
    ],
    "fonts": [{"name": "Helvetica Now Display", "license_ok": False}],  # commercial
    "visual_style": (
        "Fundal negru cu accente pastel: roz #FFA0D1, albastru #BCE7FF, mov #C1A5FC și galben "
        "#FFD268. Tematică cosmică cu planete și galaxii. Fotografii de noapte cu lumini, scene, mulțimi și "
        "familii pe Promenadă. Colțuri rotunjite și tipografie sans-serif curată."
    ),
}

ICPS: list[dict[str, Any]] = [
    {
        "name": "Familii cu copii în vacanță pe litoral",
        "age_min": 30,
        "age_max": 50,
        "minors_share": 0.4,
        "purchasing_power": "medium",
        "payer": "self",
        "group_types": ["family"],
        "motivations": [
            "O seară în care și copiii, și părinții au ce face",
            "Promenada de la 10 lei, cu intrare gratuită pentru copiii sub 5 ani",
            "Zonă împrejmuită și monitorizată 24/7",
        ],
        "pain_points": [
            "Costul unei seri în familie la mare",
            "Ce faci seara cu copiii după plajă",
            "Parcarea nu e garantată",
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
        "name": "Tineri 18–30 pentru festivalurile de la NIBIRU Arena",
        "age_min": 18,
        "age_max": 30,
        "purchasing_power": "low_medium",
        "payer": "self",
        "group_types": ["friends", "couple"],
        "motivations": [
            "Artiști internaționali la mare: Becky G la Galaxia",
            "Nopți în Arena împreună cu gașca",
            "Bilet blocat cu 10 lei, restul în rate lunare",
        ],
        "pain_points": [
            "Buget limitat",
            "Cazarea și transportul până la Costinești",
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
        "name": "Nostalgici 30–50: anii '90 și rock",
        "age_min": 30,
        "age_max": 50,
        "purchasing_power": "medium",
        "payer": "self",
        "group_types": ["couple", "friends"],
        "motivations": [
            "Artiștii tinereții lor, live: Haddaway, 2 Unlimited, Europe, Phoenix",
            "Un concediu la mare cu concerte seara",
        ],
        "pain_points": [
            "Zile de concediu puține",
            "Vor confort: acces ușor, locuri de stat, mâncare bună",
        ],
        "interests": ["muzica anilor '90", "rock românesc", "concerte", "city break"],
        "platforms": ["facebook", "instagram", "youtube"],
        "discovery_channels": ["social_media", "friends", "search"],
        "language_glottocodes": [RO],
    },
    {
        "name": "Turiști străini în vacanță pe litoralul românesc",
        "age_min": 20,
        "age_max": 40,
        "purchasing_power": "medium",
        "payer": "self",
        "group_types": ["friends", "couple"],
        "motivations": [
            "Festivaluri mari la prețuri mai mici decât în Vest",
            "Un singur loc cu mâncare, concerte și viață de noapte",
        ],
        "pain_points": [
            "Informații puține în limba lor",
            "Transportul de la aeroport (OTP sau CND)",
        ],
        "interests": ["festivaluri", "beach travel", "nightlife", "budget travel"],
        "platforms": ["instagram", "tiktok"],
        "discovery_channels": ["social_media", "search", "creators"],
        "language_glottocodes": [EN],
    },
]

INSTALMENTS = "Plătești 10 lei acum ca să blochezi prețul, iar restul în rate lunare."
REFUND = (
    "Biletele nu se returnează (excepție: anularea evenimentului de către organizator)."
)


def festival(
    name: str,
    start: str,
    end: str,
    ron: int,
    lineup: str,
    instalments: str = INSTALMENTS,
    extra: str = "",
) -> dict[str, Any]:
    lineup_text = (
        f"Line-up confirmat: {lineup}."
        if lineup
        else "Line-up-ul nu a fost anunțat încă."
    )
    return {
        "name": name,
        "description": (
            f"Festival la {ARENA}. {lineup_text} Preț oficial: {ron} lei (în EUR la cursul BCE din "
            f"11.12.2026). {instalments} {extra}{REFUND} Sub 16 ani doar cu un părinte care are bilet; "
            "16–17 ani cu acordul părinților."
        ),
        "price": eur(ron),
        "event_start": start,
        "event_end": end,
        "venue": ARENA,
        "venue_address": ADDRESS,
        "price_tiers": [],
    }


PRODUCTS: list[dict[str, Any]] = [
    {
        "name": "Promenada NIBIRU 2027 — Pick-a-day",
        "description": (
            "Acces pe Promenada NIBIRU într-o zi la alegere, de la ora 17:00. Include spectacole, concerte "
            "pe Center Stage, Muzeul Planetelor, proiecțiile MINA și peste 30 de restaurante. Preț oficial: 10 lei "
            "acum, 35 lei din 24 iulie 2027. Copiii sub 5 ani intră gratuit."
        ),
        "price": eur(10),
        "event_start": "2027-06-24",
        "event_end": "2027-09-05",
        "venue": "Promenada NIBIRU",
        "venue_address": ADDRESS,
        "price_tiers": [],
    },
    {
        "name": "Promenada NIBIRU 2027 — Any-Day",
        "description": (
            "Acces pe Promenada NIBIRU în orice zi din sezon (24 iunie – 5 septembrie 2027), de la "
            "ora 17:00. Preț oficial: 15 lei acum. Prețul crește până la 35 lei. Copiii sub 5 ani intră gratuit."
        ),
        "price": eur(15),
        "event_start": "2027-06-24",
        "event_end": "2027-09-05",
        "venue": "Promenada NIBIRU",
        "venue_address": ADDRESS,
        "price_tiers": [],
    },
    festival(
        "Galaxia 2027",
        "2027-07-15",
        "2027-07-18",
        539,
        "Becky G, Lucenzo",
        extra="În 2026 au venit la Galaxia peste 282.000 de oameni (cifra organizatorului). ",
    ),
    festival("Nebula X 2027", "2027-07-22", "2027-07-25", 199, ""),
    festival(
        "Rock Days 2027",
        "2027-07-31",
        "2027-08-01",
        239,
        "Europe, Alternosfera, Bosquito, Cargo, IRIS, Phoenix, Vița de Vie",
    ),
    festival(
        "K-Pop Days 2027",
        "2027-08-06",
        "2027-08-08",
        439,
        "",
        extra="Biletele sunt nominale. Dacă nu le personalizezi în 7 zile, plătești o taxă de 75 lei. ",
    ),
    festival(
        "STARDUST 2027",
        "2027-08-13",
        "2027-08-15",
        239,
        "2 Unlimited, ATC, C-Block, Haddaway, Nana",
        instalments="Plătești 9,9 lei acum, iar restul în 10 rate lunare de 25,30 lei.",
    ),
    festival(
        "RETROGRADE 2027",
        "2027-08-27",
        "2027-08-29",
        469,
        "Robin Thicke",
    ),
]

CAMPAIGN_DATES = {"start_date": "2027-03-01", "end_date": "2027-07-14"}

CAMPAIGNS: list[dict[str, Any]] = [
    {
        "key": "galaxia",
        "name": "Galaxia 2027 — Becky G la NIBIRU Arena",
        "objective": "ticket_sales",
        "source_country_code": "RO",
        "source_language_code": RO,
        "original_text": (
            "Becky G vine la Galaxia! Pe 15–18 iulie, NIBIRU Arena devine cel mai hot loc al verii, iar "
            "Lucenzo e deja confirmat. Blochează-ți biletul cu 10 lei, iar restul îl plătești în rate. Ne vedem "
            "în universul NIBIRU!"
        ),
        **CAMPAIGN_DATES,
        "products": ["Galaxia 2027"],
    },
    {
        "key": "promenada",
        "name": "Promenada NIBIRU 2027 — vara se trăiește împreună",
        "objective": "presale",
        "source_country_code": "RO",
        "source_language_code": RO,
        "original_text": (
            "Ce faci seara la mare? Vii pe Promenada NIBIRU: spectacole, concerte pe Center Stage, peste 30 "
            "de restaurante și Hype Play pentru cei mici. De la 10 lei, iar copiii sub 5 ani intră gratuit. Ne "
            "vedem din 24 iunie!"
        ),
        "start_date": "2027-03-01",
        "end_date": "2027-09-05",
        "products": [
            "Promenada NIBIRU 2027 — Pick-a-day",
            "Promenada NIBIRU 2027 — Any-Day",
        ],
    },
    {
        "key": "rock-days",
        "name": "Rock Days 2027 — Europe la NIBIRU",
        "objective": "ticket_sales",
        "source_country_code": "RO",
        "source_language_code": RO,
        "original_text": (
            "Europe, Phoenix, IRIS, Cargo, Alternosfera, Vița de Vie și Bosquito pe aceeași scenă, pe "
            "31 iulie și 1 august, la NIBIRU Arena. Blochează biletul cu 10 lei, iar restul în rate. Hai să "
            "cântăm împreună!"
        ),
        "start_date": "2027-03-01",
        "end_date": "2027-07-30",
        "products": ["Rock Days 2027"],
    },
    {
        "key": "stardust",
        "name": "STARDUST 2027 — anii '90 la NIBIRU",
        "objective": "ticket_sales",
        "source_country_code": "RO",
        "source_language_code": RO,
        "original_text": (
            "Haddaway, 2 Unlimited, ATC, C-Block și Nana: anii '90 revin la mare pe 13–15 august, la "
            "NIBIRU Arena. Vino cu toată familia! Blochează biletul cu 9,9 lei, iar restul în rate."
        ),
        "start_date": "2027-03-01",
        "end_date": "2027-08-12",
        "products": ["STARDUST 2027"],
    },
]

TIKTOK = "https://www.tiktok.com/@nibiru"
FEEDS = [("tiktok", TIKTOK, 600)]
# Most-viewed videos from the account's "Popular" tab (summer 2026), which are
# older than the 600 most recent posts.
POPULAR_IDS = [
    "7649785756407336215",
    "7663845961575173398",
    "7625235154633510166",
    "7669009473633258775",
    "7652988150217837846",
    "7663634024480492822",
    "7663110118241733910",
    "7666812707076590870",
    "7675088256144379158",
    "7670304903771786518",
    "7663611276781800726",
    "7621275409044294934",
    "7660991456194120982",
    "7663606799781727510",
]
EXTRA_URLS = [("tiktok", f"{TIKTOK}/video/{video_id}") for video_id in POPULAR_IDS]

# Watched frame by frame on 13.12.2026 (contact sheets + audio levels). Each entry is complete
# and overrides any earlier entry for the same id. Keys used by lib._showcase_fit:
# text_type, voice, music, aleph_credits (estimate), resolution (w, h), showcase (0-10).
INSPECTED = {
    "7711666806083308803": {
        "ignore": ["dated"],
        "speech": False,
        "onscreen_text": True,
        "campaign": "galaxia",
        "text_type": "title_cards",
        "voice": "none",
        "music": True,
        "aleph_credits": 210,
        "resolution": (576, 1024),
        "showcase": 9,
        "note": "neon-pink two-line lockup 'BECKY G / IS COMING TO GALAXIA', centred, ~4.5-10.5 s, "
        "same lettering across a few cuts, brief partial reveal at onset; music only; the 2027 "
        "headliner is confirmed on nibiru.net; in-scene Galaxia branding stays untouched",
    },
    "7695795795198545174": {
        "speech": False,
        "onscreen_text": True,
        "text_type": "static_caption",
        "voice": "none",
        "music": True,
        "aleph_credits": 364,
        "resolution": (576, 1024),
        "showcase": 7,
        "note": "one white bold two-line caption 'POV: Ai deja artiști confirmați pentru 2027' "
        "held for the whole 13 s over a dancing man in front of the NIBIRU planet balls, blue "
        "sky; music only; 576x1024 24 fps file is soft; the caption sits over the moving torso",
    },
    "7703258878229613846": {
        "ignore": ["dated"],
        "speech": False,
        "onscreen_text": True,
        "text_type": "none",
        "voice": "none",
        "music": True,
        "aleph_credits": 140,
        "resolution": (1024, 576),
        "showcase": 2,
        "note": "white bold 'ROBIN THICKE' name caption ~3-7.5 s over concert footage, then a "
        "Retrograde poster pillarboxed in a landscape 1024x576 frame; music only; the name and "
        "the poster stay as they are, so the localization is the copy and little on screen; "
        "Robin Thicke is on the RETROGRADE 2027 line-up",
    },
    "7681386814787030294": {
        "speech": False,
        "onscreen_text": True,
        "text_type": "static_caption",
        "voice": "none",
        "music": True,
        "aleph_credits": 784,
        "resolution": (576, 1024),
        "showcase": 4,
        "penalties": [
            (
                0.85,
                "dark footage flickers under a caption held for the whole 28 s (the erase "
                "would show) and the caption misspells the name on the stage screen",
            )
        ],
        "note": "one white two-line caption 'Academia de dans a Andrei Gogan la Nibiru' held for "
        "the whole 28 s over dark 60 fps concert footage with moving lights; the in-scene "
        "'ANDRA GOGAN DANCE ACADEMY' screen stays untouched (the caption spells 'Andrei')",
    },
    "7698696203701128470": {
        "ignore": ["dated"],
        "speech": False,
        "onscreen_text": True,
        "campaign": "rock-days",
        "text_type": "static_caption",
        "voice": "singing",
        "music": True,
        "aleph_credits": 764,
        "resolution": (576, 1024),
        "showcase": 4,
        "note": "one white two-line caption 'Piesa o cantam impreuna la Rock Days' (plus a heart) "
        "held for the whole 21 s across ~8 cuts; two rockers lip-sync to a song, so no "
        "voiceover: only the caption is translated and the music stays",
    },
    "7689823509492682006": {
        "speech": False,
        "onscreen_text": True,
        "text_type": "mixed",
        "voice": "none",
        "music": True,
        "aleph_credits": 291,
        "resolution": (720, 900),
        "showcase": 4,
        "penalties": [
            (
                0.8,
                "the burned-in caption names a third-party celebrity (Bobby Shmurda); rights "
                "not confirmed",
            )
        ],
        "note": "two black 'NIBIRU CORE' cards (brand phrase, stays) and a small top caption "
        "'Bobby Shmurda a ajuns in Nibiru' over shaky festival footage; 4:5 720x900",
    },
    "7689118995915541782": {
        "onscreen_text": True,
        "text_type": "mixed",
        "voice": "unknown",
        "music": True,
        "aleph_credits": 218,
        "resolution": (720, 900),
        "showcase": 4,
        "penalties": [
            (
                0.6,
                "the burned-in punchline is an alcohol joke (spritz): brand rule, never next "
                "to families/minors",
            )
        ],
        "note": "small bottom subtitles quoting live speech ('FEMEIA TA', a spritz joke) plus a "
        "black 'NIBIRU CORE' card; 4:5 720x900",
    },
    "7691372232068631831": {
        "speech": True,
        "onscreen_text": True,
        "text_type": "mixed",
        "voice": "dialogue",
        "music": False,
        "aleph_credits": 255,
        "resolution": (720, 900),
        "showcase": 3,
        "note": "three 'NIBIRU CORE' cards on black and a name-joke caption ('Albert NBN e acum "
        "Michael Jackson'); spoken Romanian dialogue and a street interview; 4:5 720x900, quiet",
    },
    "7666812707076590870": {
        "speech": True,
        "onscreen_text": True,
        "text_type": "mixed",
        "voice": "face_to_camera",
        "music": False,
        "aleph_credits": 140,
        "showcase": 2,
        "penalties": [
            (0.85, "talking face: a dubbed voiceover will not match the lips")
        ],
        "note": "opening question 'Asta de ce a intrat la Nibiru fara bilet?' with a red "
        "'Urmareste raspunsul meu!' pill and a TikTok watermark, then a man speaking Romanian "
        "to camera for the rest: the speech is the content",
    },
    "7696540259462483222": {
        "speech": False,
        "onscreen_text": False,
        "text_type": "none",
        "voice": "none",
        "music": True,
        "aleph_credits": 56,
        "resolution": (720, 1280),
        "showcase": 2,
        "note": "stylised walk through the NIBIRU park, loud music, no burned-in text found "
        "(only in-scene Lidl/CRIVIT signage): nothing for the engine to localize",
    },
    "7669009473633258775": {
        "speech": True,
        "onscreen_text": True,
        "text_type": "static_caption",
        "voice": "dialogue",
        "music": False,
        "aleph_credits": 84,
        "showcase": 2,
        "note": "backstage interview with on-camera microphones for 46 s; captions only in the "
        "first ~3 s; 2026 artists",
    },
    "7625235154633510166": {
        "speech": True,
        "onscreen_text": True,
        "text_type": "word_group_subtitles",
        "voice": "dialogue",
        "music": False,
        "aleph_credits": 2184,
        "resolution": (1446, 1080),
        "showcase": 1,
        "note": "Breaking Bad parody with Romanian dialogue and coloured subtitles for the whole "
        "60 s; ends on Beach, Please! (not a NIBIRU festival)",
    },
    "7652988150217837846": {
        "speech": True,
        "onscreen_text": False,
        "text_type": "none",
        "voice": "dialogue",
        "music": False,
        "aleph_credits": 0,
        "resolution": (1080, 1920),
        "showcase": 2,
        "note": "two men talking on a terrace for 42 s, no burned-in text",
    },
    "7663110118241733910": {
        "speech": True,
        "onscreen_text": True,
        "text_type": "static_caption",
        "voice": "face_to_camera",
        "music": False,
        "aleph_credits": 728,
        "showcase": 2,
        "note": "TikTok reply-to-comment sticker (platform element, stays) over a man answering "
        "to camera for 26 s; about entry rules for minors",
    },
    "7711442758950505750": {
        "ignore": ["dated"],
        "ignore_reason": {
            "dated": "the 25 November deadline is only in the post caption; the burned-in card "
            "says 'PRICES WILL GO UP SOON' without a date (the organization confirms it is "
            "still true before publishing)"
        },
        "speech": False,
        "onscreen_text": True,
        "campaign": "galaxia",
        "text_type": "title_cards",
        "voice": "none",
        "music": True,
        "aleph_credits": 420,
        "resolution": (576, 1024),
        "showcase": 7,
        "note": "chrome wide-lettered cards over crowd and aerial shots: 'THE ONE AND ONLY' "
        "(enters at the frame edge), 'BECKY G', 'IS COMING TO', 'GALAXIA', 'PRICES WILL GO UP "
        "SOON'; ~15 s of text in 6 short windows; music only; ends on a Galaxia 15-18 July 2027 "
        "poster that stays as it is; names stay, the three sentences are re-lettered",
    },
    "7682851007394745602": {
        "speech": False,
        "onscreen_text": True,
        "text_type": "static_caption",
        "voice": "none",
        "music": True,
        "aleph_credits": 112,
        "resolution": (576, 1024),
        "showcase": 6,
        "note": "11 s NIBIRU teaser: glowing sign and purple moon, then one small pink two-line "
        "caption 'ȘTIȚI UNDE NE REVEDEM ÎN 2027' at the top for ~4 s over a dark fade; music "
        "only; the cheapest full example, but the caption is small",
    },
    "7710317435659898134": {
        "ignore": ["past_edition"],
        "ignore_reason": {
            "past_edition": "false keyword match (\"fostu'\" is 'the ex'); the caption is about "
            "July 2027"
        },
        "speech": False,
        "onscreen_text": True,
        "campaign": "galaxia",
        "text_type": "static_caption",
        "voice": "singing",
        "music": True,
        "aleph_credits": 896,
        "resolution": (1080, 1920),
        "showcase": 5,
        "penalties": [
            (
                0.85,
                "unidentified performer on stage with live vocals: artist rights not "
                "confirmed, and the caption has to be erased under 32 s of 60 fps stage footage",
            )
        ],
        "note": "one plain white caption for the whole 32 s: 'POV: E iulie 2027, ești cu fetele "
        "la Galaxia, ai un mesaj necitit de la fostu', viața e bună.'; live singing, so no "
        "voiceover",
    },
    "7711734670571867414": {
        "ignore": ["dated"],
        "speech": False,
        "onscreen_text": True,
        "campaign": "galaxia",
        "text_type": "static_caption",
        "voice": "singing",
        "music": True,
        "aleph_credits": 168,
        "resolution": (1080, 1920),
        "showcase": 3,
        "note": "the only burned-in text is the name 'BECKY G' in chrome lettering (~4-6 s) over "
        "concert footage with singing: nothing to translate",
    },
    "7707354657810795798": {
        "speech": False,
        "onscreen_text": True,
        "campaign": "rock-days",
        "text_type": "title_cards",
        "voice": "none",
        "music": True,
        "aleph_credits": 224,
        "resolution": (1920, 1080),
        "showcase": 1,
        "penalties": [
            (
                0.35,
                "the Rock Days end card carries a 2021 edition badge; landscape 1920x1080",
            )
        ],
        "note": "EUROPE band logo over a crowd, then a flat Rock Days line-up end card: names "
        "only, nothing to translate",
    },
    "7703282711523282198": {
        "speech": False,
        "onscreen_text": True,
        "campaign": "stardust",
        "text_type": "title_cards",
        "voice": "none",
        "music": True,
        "aleph_credits": 840,
        "showcase": 2,
        "note": "42 s STARDUST line-up: ~10 artist-name cards in plain bold white (ATC, NANA, "
        "2 UNLIMITED, PARADISIO, C-BLOCK...), no sentence to translate; the festival is not "
        "named in the video",
    },
    "7697611861520321814": {
        "speech": True,
        "onscreen_text": True,
        "text_type": "word_group_subtitles",
        "voice": "dialogue",
        "music": True,
        "aleph_credits": 224,
        "showcase": 2,
        "note": "8 s handheld street-football clip with tiny white subtitles ('POV: ai strâns "
        "mulți artiști internaționali la Nibiru...'); people on camera, low polish",
    },
}


# Real creators for the creator library. Each business email was read verbatim
# on the public page in raw_profile["email_source_url"] (checked 2026-12-13);
# followers stay unknown because no public page stated a verifiable count.
CREATORS: list[dict[str, Any]] = [
    {
        "platform": "other",
        "external_id": "carlasdreams",
        "username": "carlasdreams",
        "display_name": "Carla's Dreams",
        "profile_url": "https://www.carlasdreams.com",
        "external_url": "https://www.carlasdreams.com",
        "contact_email": "booking@globalrecords.com",
        "category_name": "singer_musician",
        "followers_count": None,
        "raw_profile": {
            "source": "public-web research, verified 2026-12-13",
            "email_source_url": "https://www.carlasdreams.com",
            "email_source_excerpt": "Booking: +40 757 104 166 / "
            "booking@globalrecords.com",
            "fit_reason": "Pop/urban act with a large 16-30 audience in Romania "
            "and Moldova, with a track record at big festivals. "
            "Strong fit for a youth-focused beach festival.",
            "brand_safety_notes": "The email is the Global Records booking "
            "inbox, not a personal address. No hip-hop "
            "credentials, so it is a pop-urban crossover.",
            "followers": "unknown",
        },
    },
    {
        "platform": "other",
        "external_id": "smiley",
        "username": "smiley",
        "display_name": "Smiley",
        "profile_url": "https://smiley.ro",
        "external_url": "https://smiley.ro/contact/",
        "contact_email": "alexandru@hahahaproduction.com",
        "category_name": "singer_musician",
        "followers_count": None,
        "raw_profile": {
            "source": "public-web research, verified 2026-12-13",
            "email_source_url": "https://smiley.ro/contact/",
            "email_source_excerpt": "Booking: Alexandru Gheorghe, "
            "alexandru@hahahaproduction.com, "
            "+40729957925",
            "fit_reason": "Mainstream Romanian pop/urban star with a broad 16-30 "
            "audience and strong festival and TV presence.",
            "brand_safety_notes": "The page also lists a separate marketing "
            "contact, catalina@hahahaproduction.com. "
            "Verified: the page lists the email under "
            "Alexandru Gheorghe in the Booking section.",
            "followers": "unknown",
        },
    },
    {
        "platform": "other",
        "external_id": "mihaibobonete",
        "username": "mihaibobonete",
        "display_name": "Mihai Bobonete",
        "profile_url": "https://www.mihaibobonete.ro",
        "external_url": "https://www.mihaibobonete.ro/contact",
        "contact_email": "contact@mihaibobonete.ro",
        "category_name": "other_public_figure",
        "followers_count": None,
        "raw_profile": {
            "source": "public-web research, verified 2026-12-13",
            "email_source_url": "https://www.mihaibobonete.ro/contact",
            "email_source_excerpt": "For media requests, collaborations, or "
            "other matters, write to "
            '"contact@mihaibobonete.ro."',
            "fit_reason": "Romanian comedian, actor and TV personality who hosts "
            "the Da Bravo! podcast and works on TV. Known to 16-30 "
            "year olds, with a good fit for entertainment content.",
            "brand_safety_notes": "Not a music figure. A comedy audience may be "
            "older than the festival's core.",
            "followers": "unknown",
        },
    },
]


REEL_RULES = lib.ReelRules(
    campaign_topics=[
        (r"galaxia|becky g|lucenzo", "galaxia"),
        (r"rock days|europe|rocker|phoenix|iris\b", "rock-days"),
        (r"stardust|haddaway|anii '?90", "stardust"),
    ],
    default_campaign="promenada",
    dated=[
        (
            r"reduceri|reducer|ultima (zi|sansa|seara)|emag|black friday|1 leu|\bleu\b|la doar|"
            r"\d+ ?lei|preturi|cresc?e in \d|maine|\bluni\b|decembrie|noiembrie|amr|stock",
            "dated or expired offer (eMAG Days, Black Friday, last-day discounts)",
        ),
        (
            r"craciun|brad|mos |colind",
            "Christmas content, out of season for a summer campaign",
        ),
        (
            r"replying to",
            "reply to a comment: makes no sense without the original comment",
        ),
    ],
    past_edition=[
        (
            r"ozuna|busta|mariah|la familia|\beve\b|timbaland|ken carson|tzanca|bogdan|"
            r"retrograde, romania|a fost",
            "shows a 2026 artist or edition (report item #14)",
        ),
    ],
    rights=[
        (
            r"kfc|taco bell|dan negru|bacalbasa|breaking bad|peak reference|puya|"
            r"banca transilvania|5 to go",
            "third-party brand or celebrity; rights not confirmed",
        ),
        (
            r"spritz|bere\b|beraria|alcool|shot",
            "alcohol theme (brand rule: never next to families/minors)",
        ),
        (
            r"petre|albertnbn|itsbetobih|bunica lui",
            "influencer in-joke: means little outside Romania, so it localizes poorly",
        ),
    ],
    # Facts checked by watching the shortlisted clips (13.12.2026).
    verified={
        **{
            video_id: {
                "exclude": "concert clip of a 2026 headliner (past edition, song rights not "
                "ours); only a one-line caption to localize"
            }
            for video_id in (
                "7663845961575173398",
                "7663634024480492822",
                "7680209907076844822",
            )
        },
        "7621275409044294934": {
            "exclude": "TV broadcast footage in a meme collage: third-party rights"
        },
        "7711433948731133206": {
            "exclude": "no longer downloadable (removed or restricted)"
        },
        "7706851400407338262": {
            "speech": False,
            "onscreen_text": False,
            "note": "face-cutout meme, music only",
        },
        "7706455138365426966": {
            "speech": False,
            "onscreen_text": False,
            "note": "influencer dance clip, music only",
        },
        "7709087014527782166": {
            "exclude": "GTA V gameplay and a GTA VI logo parody: third-party IP"
        },
        "7681587488099486998": {
            "speech": False,
            "onscreen_text": True,
            "note": "2026 season aftermovie",
            "penalties": [
                (
                    0.35,
                    "thanks visitors for the 2026 season; 2026 artist names on the stage screens",
                )
            ],
        },
        "7682839276450549014": {
            "onscreen_text": True,
            "note": "STARDUST teaser with artist name cards",
            "penalties": [
                (
                    0.35,
                    "name cards for Dr. Alban, Mr. President and Kaoma, who are not on the current line-up",
                )
            ],
        },
        "7703973040945712406": {
            "speech": True,
            "onscreen_text": True,
            "campaign": "stardust",
            "note": "Kaoma announces herself for STARDUST, with burned-in subtitles",
            "penalties": [
                (
                    0.35,
                    "Kaoma is not on nibiru.net's current STARDUST line-up, so the fact check would flag it",
                )
            ],
        },
        "7703894403525479702": {
            "speech": True,
            "onscreen_text": True,
            "note": "Selly answers viewers' comments to camera",
            "penalties": [
                (
                    0.6,
                    "rapid replies to comments: dense speech breaks the voiceover budget",
                )
            ],
        },
        **INSPECTED,
    },
    max_per_title=1,
)


def _label(index: int, pick: lib.Pick) -> str:
    title = pick.candidate.title.split("#")[0].strip() or "reel"
    return f"NIBIRU reel {index + 1:02d} — {title[:60]}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--api-url", default=lib.PRODUCTION_API_URL)
    parser.add_argument("--email")
    parser.add_argument("--password")
    parser.add_argument("--yt-dlp", dest="yt_dlp")
    parser.add_argument("--ffmpeg-location")
    parser.add_argument(
        "--refresh-reels", action="store_true", help="list the account again"
    )
    parser.add_argument(
        "--select-only",
        action="store_true",
        help="choose and download reels, then stop",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    yt_dlp = lib.find_yt_dlp(args.yt_dlp)
    picks = lib.choose_reels(
        yt_dlp=yt_dlp,
        selection_file=SELECTION_FILE,
        feeds=FEEDS,
        extra_urls=EXTRA_URLS,
        full_metadata=False,
        rules=REEL_RULES,
        refresh=args.refresh_reels,
    )
    lib.schedule(picks, "2027-03-01", 7, _label)
    files = lib.download_reels(yt_dlp, picks, REELS_DIR, args.ffmpeg_location)
    if args.select_only:
        return 0

    credentials = lib.load_credentials(
        ASSETS / "demo_account.json", args.email, args.password
    )
    lib.download_file(LOGO_URL, LOGO_FILE)
    api = lib.Api(args.api_url)
    lib.ensure_user(api, credentials["email"], credentials["password"], FULL_NAME)
    org_id = lib.ensure_organization(api, ORGANIZATION)
    lib.ensure_profile(api, org_id, PROFILE)
    lib.ensure_brand(api, org_id, BRAND, LOGO_FILE, GUIDE_FILE)
    lib.ensure_icps(api, org_id, ICPS)
    product_ids = lib.ensure_products(api, PRODUCTS)
    campaign_ids = lib.ensure_campaigns(api, CAMPAIGNS, product_ids)
    lib.ensure_creators(api, org_id, CREATORS)
    lib.ensure_shorts(api, picks, files, campaign_ids)
    lib.reindex_search(api)
    knowledge = lib.refresh_embeddings(
        api, org_id, "Cât costă biletul la Galaxia 2027 și se poate plăti în rate?"
    )
    problems = lib.verify(api, org_id, list(campaign_ids.values()))
    lib.write_summary(
        SUMMARY_FILE,
        title="Cont demo Outreacher — NIBIRU",
        api_url=args.api_url,
        email=credentials["email"],
        script="seed_nibiru.py",
        org_lines=[
            "## Ce conține contul",
            "",
            "- **Organizație:** NIBIRU (nibiru.net), RO, română + engleză, 6 piețe IAB.",
            f"- **Brand:** voce, culori și font de pe site, logo oficial, ghid `{GUIDE_FILE.name}`.",
            f"- **ICP-uri:** {', '.join(icp['name'] for icp in ICPS)}.",
            f"- **Produse (lei → EUR la cursul BCE 5,3491):** {', '.join(str(p['name']) for p in PRODUCTS)}.",
            f"- **Campanii:** {', '.join(c['name'] for c in CAMPAIGNS)}.",
            f"- **Creatori în bibliotecă (email de business verificat public):** {', '.join(c['display_name'] for c in CREATORS)}.",
            "- Beach, Please! nu mai e inclus: e un festival separat, care nu apare pe nibiru.net.",
        ],
        picks=picks,
        knowledge=knowledge,
        problems=problems,
    )
    for problem in problems:
        logging.warning("⚠ %s", problem)
    logging.info("Summary written to %s", SUMMARY_FILE)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
