"""Create (or refresh) the Bible Chat demo account in Outreacher.

Puts everything we found on the web about Bible Chat (the Romanian-founded AI
Bible app, thebiblechat.com) into the account: organization, profile and
markets, brand with logo and a Markdown brand guide, ICPs, subscription plans
as products, two campaigns, and the five official reels most likely to give
the best result after our localization campaign run. Finally it rebuilds the
organization knowledge index, which generates the embeddings, and verifies
the account.

Runs with the standard library only (macOS system Python 3.9). By default it
targets production:

    python3 backend/scripts/seed_biblechat.py --email <email> --password <password>
    python3 backend/scripts/seed_biblechat.py --api-url http://localhost:8000

Credentials are stored after the first run in
``demo_assets/biblechat/demo_account.json`` (git-ignored). Reels are listed and
downloaded with ``yt-dlp`` (``--yt-dlp PATH``; ``--ffmpeg-location`` enables
full-resolution YouTube downloads). The candidate metrics and the selection
are cached in ``demo_assets/biblechat/reels/selection.json``, and the MP4s are
git-ignored. Pass ``--refresh-reels`` to list the channels again.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

import demo_seed_lib as lib

SCRIPT_DIR = Path(__file__).resolve().parent
ASSETS = SCRIPT_DIR / "demo_assets" / "biblechat"
REELS_DIR = ASSETS / "reels"
SELECTION_FILE = REELS_DIR / "selection.json"
GUIDE_FILE = ASSETS / "ghid-brand-biblechat.md"
LOGO_FILE = ASSETS / "logo.png"
LOGO_URL = "https://thebiblechat.com/bible-icon.png"
SUMMARY_FILE = SCRIPT_DIR.parent.parent / "DEMO_ACCOUNT_BIBLECHAT.md"

FULL_NAME = "Bible Chat (demo)"

EN, ES, PT, DE, FR, RO, IT, PL, NL = (
    "stan1293",
    "stan1288",
    "port1283",
    "stan1295",
    "stan1290",
    "roma1327",
    "ital1282",
    "poli1260",
    "dutc1256",
)

ORGANIZATION: dict[str, Any] = {
    "name": "Bible Chat",
    "website": "https://thebiblechat.com",
    "industry_code": "5829",  # ISIC 5829 — Other software publishing (mobile app)
    "home_country_code": "RO",  # Romanian-founded; ~70 % of users are in the US
    "primary_language_code": EN,
    "additional_language_codes": [ES, PT, DE, FR, RO, IT, PL, NL],
}

PROFILE: dict[str, Any] = {
    "description": (
        "Bible Chat is a Christian AI app, launched in 2023 by a Romanian-founded team. "
        "It lets people talk to the Bible, ask faith questions, request prayers and "
        "study Scripture. Features include a daily verse and devotional, a Verse Finder, the audio "
        "Bible, 2,000+ lessons and kids' Bible stories, in 17 languages, on iOS and "
        "Android. The company says over 40M Christians use it, and about 70% of users "
        "are in the US. App Store rating: 4.9★ from ~382K ratings."
    ),
    "positioning": (
        "The #1 faith app: a companion available at any hour for Christians who want "
        "to hear God in the noise of everyday life. It is grounded in Scripture, users choose their "
        "translation and denomination, and pastors and scholars review sensitive topics. "
        "Free to start, with Premium unlocking unlimited conversations after a 7-day "
        "free trial."
    ),
    "market_ids": [
        "ef26f5fe-8327-57c2-9b14-c37b0ad27275",  # Religion & Spirituality (IAB content)
        "7cffa39e-1c03-56ad-aad7-4b0cb1367f66",  # Christianity
        "583e3a13-50d7-5dd9-852e-dd198bd78d3e",  # Spirituality
        "6f6ffc53-63d9-5078-923d-db1b3c650a13",  # Books Apps (IAB audience)
        "ebdc6045-75c8-51bf-bd0e-e91b23d2bf35",  # Lifestyle Apps
        "c44b22ef-5b13-5731-9434-75aac5a6024e",  # Family and Parenting
    ],
}

BRAND: dict[str, Any] = {
    "voice": {
        "description": (
            "Warm, devotional and personal. We speak to the reader as 'you', in short, "
            "hopeful sentences, and invite rather than pressure. We quote Scripture exactly, "
            "name the translation, and stay neutral between denominations. Examples: 'Grow "
            "Your Faith Daily.' 'Talk to the Bible.'"
        ),
        "tags": ["warm", "devotional", "hopeful", "personal", "respectful"],
    },
    "slang_level": "none",
    "colors": [
        {"hex": "#FF93D9", "role": "primary"},
        {"hex": "#FFD268", "role": "secondary"},
        {"hex": "#ED9400", "role": "accent"},
        {"hex": "#FFF2FB", "role": "background"},
        {"hex": "#303030", "role": "text"},
    ],
    "fonts": [
        {"name": "Inter", "license_ok": True},  # SIL Open Font License
        {"name": "Helvetica Now Display", "license_ok": False},  # commercial, unknown
    ],
    "visual_style": (
        "Soft pink backgrounds (#FFF2FB) with pink #FF93D9 and warm yellow #FFD268 "
        "accents. Phone screens showing the chat and verse cards, gentle light, everyday "
        "people reading or praying. Rounded cards and clean sans-serif type (Inter)."
    ),
}

ICPS: list[dict[str, Any]] = [
    {
        "name": "US Christians building a daily faith habit",
        "age_min": 25,
        "age_max": 54,
        "purchasing_power": "medium",
        "payer": "self",
        "group_types": ["solo"],
        "motivations": [
            "Read and understand Scripture every day, without a theology degree",
            "Get a Bible-grounded answer at any hour, in plain words",
            "Personal prayers and a devotional plan that fit a busy day",
        ],
        "pain_points": [
            "The Bible feels hard to understand alone",
            "Starting a reading plan and giving up after a week",
            "Generic AI chatbots that misquote Scripture",
        ],
        "interests": [
            "christianity",
            "bible study",
            "prayer",
            "devotionals",
            "podcasts",
        ],
        "platforms": ["tiktok", "instagram", "facebook", "youtube"],
        "discovery_channels": ["social_media", "creators", "search"],
        "language_glottocodes": [EN],
    },
    {
        "name": "Christian parents sharing faith with their kids",
        "age_min": 28,
        "age_max": 50,
        "purchasing_power": "medium",
        "payer": "self",
        "group_types": ["family"],
        "motivations": [
            "Bible stories children can follow",
            "A shared prayer or verse at bedtime",
            "Answers to the hard questions kids ask about God",
        ],
        "pain_points": [
            "Little time for family devotion",
            "Worry that screens push faith out of the home",
        ],
        "interests": ["parenting", "christianity", "bible stories", "family"],
        "platforms": ["facebook", "instagram", "youtube"],
        "discovery_channels": ["social_media", "friends", "search"],
        "language_glottocodes": [EN, ES],
    },
    {
        "name": "Pastors and Bible-study leaders",
        "age_min": 30,
        "age_max": 65,
        "purchasing_power": "medium",
        "payer": "self",
        "group_types": ["solo"],
        "motivations": [
            "Prepare sermons and small-group studies faster",
            "Find verses by topic and cross-check translations",
        ],
        "pain_points": [
            "Preparation time every week",
            "Need for accurate, denomination-aware references",
        ],
        "interests": ["theology", "preaching", "church leadership", "bible study"],
        "platforms": ["facebook", "youtube"],
        "discovery_channels": ["friends", "search", "events"],
        "language_glottocodes": [EN],
    },
    {
        "name": "Young believers discovering faith on social media",
        "age_min": 18,
        "age_max": 27,
        "purchasing_power": "low_medium",
        "payer": "self",
        "group_types": ["solo", "friends"],
        "motivations": [
            "Faith content that speaks their language",
            "Replace doom-scrolling with a daily verse",
        ],
        "pain_points": [
            "Feeling alone in their faith",
            "Distraction and anxiety from social media",
        ],
        "interests": [
            "christian music",
            "faith content",
            "self-improvement",
            "journaling",
        ],
        "platforms": ["tiktok", "instagram", "youtube"],
        "discovery_channels": ["social_media", "creators"],
        "language_glottocodes": [EN, ES, PT],
    },
]

TRIAL = "7-day free trial; prices from the German App Store, 13.12.2026."

PRODUCTS: list[dict[str, Any]] = [
    {
        "name": "Bible Chat Premium — yearly",
        "description": (
            "Unlimited AI conversations grounded in Scripture, personalised prayers, "
            "devotional plans, Bible stories and verse explanations, billed yearly. "
            f"{TRIAL} A €29.99 yearly offer is also listed; in the US the plan costs $39.99–$59.99."
        ),
        "price": "39.99",
        "price_tiers": [],
    },
    {
        "name": "Bible Chat Premium — monthly",
        "description": f"All Premium features, billed monthly. {TRIAL} US price: $12.99.",
        "price": "9.99",
        "price_tiers": [],
    },
    {
        "name": "Bible Chat Premium — weekly",
        "description": (
            f"All Premium features, billed weekly. {TRIAL} A €6.99 variant is also listed. "
            "US price: $4.99–$5.99."
        ),
        "price": "5.99",
        "price_tiers": [],
    },
    {
        "name": "Bible Chat Lite — monthly",
        "description": f"Entry plan with more AI chats than the free tier, billed monthly. {TRIAL}",
        "price": "5.99",
        "price_tiers": [],
    },
    {
        "name": "Bible Chat Standard — weekly",
        "description": f"Standard plan, billed weekly. {TRIAL} US price: $2.99.",
        "price": "2.99",
        "price_tiers": [],
    },
]

CAMPAIGNS: list[dict[str, Any]] = [
    {
        "key": "ask-the-bible",
        "name": "Ask the Bible anything — 7-day free trial",
        # The app's objectives are event-centric; ticket_sales stands for paid sign-ups.
        "objective": "ticket_sales",
        "source_country_code": "US",
        "source_language_code": EN,
        "original_text": (
            "Got a question about your faith? Ask the Bible directly. Bible Chat gives "
            "you clear answers grounded in Scripture, a daily verse and prayers written "
            "for you, in the translation you trust. Rated 4.9★ on the App Store. Start "
            "your 7-day free trial."
        ),
        "start_date": "2027-01-04",
        "end_date": "2027-03-28",
        "products": ["Bible Chat Premium — yearly", "Bible Chat Premium — weekly"],
    },
    {
        "key": "bible-stories",
        "name": "Bible stories, explained in under a minute",
        "objective": "awareness",
        "source_country_code": "US",
        "source_language_code": EN,
        "original_text": (
            "Noah's Ark, David and Goliath, Daniel in the lions' den: the stories you "
            "grew up with, told in under a minute. Explore 2,000+ Bible lessons and ask "
            "Bible Chat anything about what you just heard. Download Bible Chat."
        ),
        "start_date": "2027-01-04",
        "end_date": "2027-03-28",
        "products": ["Bible Chat Premium — monthly"],
    },
]

CHANNEL = "https://www.youtube.com/channel/UCq-zYscdvJu3Xn16NSegr7Q/shorts"
FEEDS = [("youtube", CHANNEL, 250)]
# TikTok @biblechatapp and Instagram @the.biblechat do not list videos to
# anonymous clients (checked 13.12.2026), so the official YouTube Shorts
# channel is the candidate pool.

# Watched frame by frame on 13.12.2026 (contact sheets + audio levels). Each entry is complete
# and overrides any earlier entry for the same id. Keys used by lib._showcase_fit:
# text_type, voice, music, aleph_credits (estimate), resolution (w, h), showcase (0-10).
_STORY = "AI-illustrated Bible story with English narration (TTS can replace it, no music bed)"
_SUBS = "1-3 word subtitles over the whole runtime"
_FACE = "the recurring AI old-man face looks like it is speaking (lip mismatch after dubbing)"
INSPECTED = {
    "3oq7Fm0dMtk": {
        "speech": False,
        "onscreen_text": True,
        "campaign": "ask-the-bible",
        "text_type": "static_caption",
        "voice": "none",
        "music": True,
        "aleph_credits": 420,
        "resolution": (1080, 1920),
        "showcase": 8,
        "penalties": [
            (
                0.9,
                "testimonial card uses a placeholder persona ('Estelle Darcy') and a "
                "third-party song bed: the organization must confirm both before publishing",
            )
        ],
        "note": "one static tweet-style testimonial card ('I replaced social media with Bible "
        "Chat...') over looping sunset-lake footage for the whole 15 s, no cuts, music only; "
        "true 9:16 1080x1920; small dense text, so re-letter from a full-resolution frame",
    },
    "CWPCG_XhW90": {
        "speech": False,
        "onscreen_text": True,
        "text_type": "mixed",
        "voice": "none",
        "music": True,
        "aleph_credits": 450,
        "resolution": (1080, 1620),
        "showcase": 6,
        "note": "same 'Estelle Darcy' testimonial card as 3oq7Fm0dMtk plus a 1 s hook caption; "
        "2:3 frame, duplicate content",
    },
    "qmx_esg51PA": {
        "speech": False,
        "onscreen_text": True,
        "text_type": "static_caption",
        "voice": "none",
        "music": True,
        "aleph_credits": 420,
        "resolution": (1080, 1350),
        "showcase": 5,
        "note": "same testimonial card as 3oq7Fm0dMtk in a 4:5 frame, duplicate content",
    },
    "w5XSO3dVTdE": {
        "speech": False,
        "onscreen_text": True,
        "text_type": "mixed",
        "voice": "none",
        "music": True,
        "aleph_credits": 690,
        "showcase": 5,
        "penalties": [
            (
                0.9,
                "on-screen Scripture must be swapped for an established translation "
                "(e.g. Cornilescu), not machine-translated; the glowing title is animated",
            )
        ],
        "note": "'Coldest bible verses Part 2': glowing title, then four verse cards (Romans "
        "12:19, Proverbs 3:5, Psalm 23:4, Psalm 37:13) held ~3 s each over AI portraits; music "
        "only (no voice heard, not verified by transcript)",
    },
    "AcTDDsf16IQ": {
        "speech": True,
        "onscreen_text": True,
        "campaign": "bible-stories",
        "text_type": "mixed",
        "voice": "narration",
        "music": False,
        "aleph_credits": 910,
        "showcase": 5,
        "note": f"Noah's Ark, 25 s: {_STORY}; a static green 'Noah's Ark' label in the first "
        f"~3 s, then {_SUBS}; {_FACE} mid-reel",
    },
    "qOOmbiKVwV4": {
        "speech": True,
        "onscreen_text": True,
        "campaign": "bible-stories",
        "text_type": "word_group_subtitles",
        "voice": "narration",
        "music": False,
        "aleph_credits": 1201,
        "showcase": 4,
        "note": f"Genesis, 33 s: {_STORY}; {_SUBS}, no title card; {_FACE}",
    },
    "zB5bgf3nV6I": {
        "speech": True,
        "onscreen_text": True,
        "campaign": "bible-stories",
        "text_type": "word_group_subtitles",
        "voice": "narration",
        "music": False,
        "aleph_credits": 947,
        "showcase": 4,
        "note": f"The Last Supper, 26 s: {_STORY}; {_SUBS}; more than half the frames show "
        "the speaking AI old-man face",
    },
    "9Tse5baIY5Q": {
        "speech": True,
        "onscreen_text": True,
        "campaign": "bible-stories",
        "text_type": "word_group_subtitles",
        "voice": "narration",
        "music": False,
        "aleph_credits": 1856,
        "showcase": 3,
        "note": f"Tower of Babel, 51 s: {_STORY}; {_SUBS} (only the first ~21 s were "
        f"inspected); {_FACE}",
    },
    "QgFwQVSj_rY": {
        "speech": True,
        "onscreen_text": True,
        "campaign": "bible-stories",
        "text_type": "word_group_subtitles",
        "voice": "narration",
        "music": False,
        "aleph_credits": 1274,
        "showcase": 3,
        "note": f"Loaves and fishes, 35 s: {_STORY}; {_SUBS}; {_FACE}",
    },
    "hcSIA8hy0-M": {
        "speech": True,
        "onscreen_text": True,
        "campaign": "bible-stories",
        "text_type": "word_group_subtitles",
        "voice": "narration",
        "music": False,
        "aleph_credits": 1750,
        "resolution": (1008, 1920),
        "showcase": 3,
        "note": f"Daniel in the lions' den, 47 s: {_STORY}; yellow lower-third subtitles over "
        "the whole runtime; intercut bearded talking head",
    },
    "iwOBIK-wZBA": {
        "speech": True,
        "onscreen_text": True,
        "campaign": "bible-stories",
        "text_type": "word_group_subtitles",
        "voice": "narration",
        "music": False,
        "aleph_credits": 1350,
        "showcase": 3,
        "note": f"David and Goliath, 37 s: {_STORY}; ~30 subtitle windows over dense cuts and "
        "blur transitions; old-man close-ups",
    },
    "DOJ15U7AzSw": {
        "speech": True,
        "onscreen_text": True,
        "campaign": "bible-stories",
        "text_type": "word_group_subtitles",
        "voice": "narration",
        "music": False,
        "aleph_credits": 1420,
        "showcase": 3,
        "note": "Ten Commandments, 39 s: narration, small caps subtitles throughout; the opening "
        "title has a source typo ('COMMANDMENDS'); quiet audio (-27 dB mean); speaking AI face",
    },
    "YYcotNcjoyM": {
        "speech": True,
        "onscreen_text": True,
        "campaign": "bible-stories",
        "text_type": "word_group_subtitles",
        "voice": "face_to_camera",
        "music": False,
        "aleph_credits": 2111,
        "showcase": 2,
        "penalties": [
            (0.8, "talking face: a dubbed voiceover will not match the lips")
        ],
        "note": "Bronze Serpent, 58 s: a real-looking preacher speaks to camera between art "
        "shots; very small low-contrast subtitles near the bottom for the whole runtime",
    },
    "dJbQa5fu6Lg": {
        "speech": True,
        "onscreen_text": True,
        "campaign": "bible-stories",
        "text_type": "word_group_subtitles",
        "voice": "face_to_camera",
        "music": False,
        "aleph_credits": 1640,
        "showcase": 2,
        "penalties": [
            (0.8, "talking face: a dubbed voiceover will not match the lips")
        ],
        "note": "Moses, 44 s: one static AI portrait speaking in first person, subtitles "
        "throughout",
    },
    "J21SbeNX4v0": {
        "speech": False,
        "onscreen_text": True,
        "campaign": "ask-the-bible",
        "text_type": "title_cards",
        "voice": "dialogue",
        "music": True,
        "aleph_credits": 84,
        "resolution": (1080, 1350),
        "showcase": 6,
        "penalties": [
            (
                0.9,
                "the audio is a trend sound (music plus a sampled TV-drama line): third-party "
                "rights to confirm; it is left untouched and gets no voiceover",
            )
        ],
        "note": "'Using Bible Chat', 8 s: four one-word cards in red-outlined bold lettering "
        "('I CAN'T / DO / THIS / ANYMORE', ~0.8-2.8 s) over a hooded man at night, then a screen "
        "recording of the app (typing 'I feel so sad :(' and the Psalm 34:18 answer), which "
        "stays as recorded; 4:5 1080x1350; watched from a 2.5 fps sheet, audio from captions "
        "and levels",
    },
    "pw-UCTM1ujw": {
        "speech": True,
        "onscreen_text": True,
        "campaign": "ask-the-bible",
        "text_type": "static_caption",
        "voice": "face_to_camera",
        "music": False,
        "aleph_credits": 336,
        "showcase": 2,
        "penalties": [
            (
                0.6,
                "a synthetic presenter (D-ID watermark) reads a store review to camera: "
                "talking face, and the review must be shown to be a real one",
            )
        ],
        "note": "AI avatar speaking to camera for 12 s with a five-star review card ('This is "
        "the REAL DEAL') over the chest; D-ID watermark",
    },
    "sXP3qIAJq7U": {
        "onscreen_text": True,
        "campaign": "ask-the-bible",
        "text_type": "mixed",
        "voice": "unknown",
        "aleph_credits": 252,
        "showcase": 3,
        "note": "tweet-style testimonial card ('Grace Thompson @grace_t') on white for 9 s with a "
        "moving word highlight: the 'Get Answers' template again (persona not verified)",
    },
}


# Real creators for the creator library. Each business email was read verbatim
# on the public page in raw_profile["email_source_url"] (checked 2026-12-13);
# followers stay unknown because no public page stated a verifiable count.
CREATORS: list[dict[str, Any]] = [
    {
        "platform": "other",
        "external_id": "skillet.com",
        "username": "skillet.com",
        "display_name": "Skillet",
        "profile_url": "https://www.skillet.com/",
        "external_url": "https://www.skillet.com/contact",
        "contact_email": "Tony@platformartists.com",
        "category_name": "singer_musician",
        "followers_count": None,
        "raw_profile": {
            "source": "public-web research, verified 2026-12-13",
            "email_source_url": "https://www.skillet.com/contact",
            "email_source_excerpt": "General Booking (Platform Artists): "
            "Tony@platformartists.com",
            "fit_reason": "Long-running Christian rock band with a large "
            "faith-based audience; Christian/faith-forward and "
            "family friendly. Booking is via their agent, listed "
            "on the official contact page.",
            "brand_safety_notes": "Contact is the band's booking agent (Platform "
            "Artists), not a personal address. Rock genre, "
            "but widely accepted in Christian circles; no "
            "known controversies checked.",
            "followers": "unknown",
        },
    },
    {
        "platform": "youtube",
        "external_id": "christianthedirector",
        "username": "christianthedirector",
        "display_name": "Christian the Director",
        "profile_url": "https://christianthedirector.com/",
        "external_url": "https://www.christianthedirector.com/contact",
        "contact_email": "christiantheedirector@gmail.com",
        "category_name": "youtuber",
        "followers_count": None,
        "raw_profile": {
            "source": "public-web research, verified 2026-12-13",
            "email_source_url": "https://www.christianthedirector.com/contact",
            "email_source_excerpt": "Connect With Us: "
            "christiantheedirector@gmail.com and "
            "CtdMinistriesinfo@gmail.com",
            "fit_reason": "Faith creator whose site has YouTube Bible study "
            "lives, a Prayer Request page and a mentorship "
            "program.",
            "brand_safety_notes": "The published address is a Gmail account on "
            "the official site, so it is lower-grade than "
            "a dedicated business inbox. Channel size is "
            "unverified and may be small.",
            "followers": "unknown",
        },
    },
    {
        "platform": "other",
        "external_id": "alexmcfarland.com",
        "username": "alexmcfarland.com",
        "display_name": "Alex McFarland",
        "profile_url": "https://alexmcfarland.com/",
        "external_url": "https://alexmcfarland.com/speaking/",
        "contact_email": "booking@alexmcfarland.com",
        "category_name": "other_public_figure",
        "followers_count": None,
        "raw_profile": {
            "source": "public-web research, verified 2026-12-13",
            "email_source_url": "https://alexmcfarland.com/speaking/",
            "email_source_excerpt": "Email us at booking@alexmcfarland.com",
            "fit_reason": "Christian apologist, author and speaker. He hosts a "
            "daily radio show on 200+ stations and has a YouTube "
            "channel, which suits a Scripture-study app.",
            "brand_safety_notes": "Apologetics and cultural commentary. Some "
            "views may be politically conservative, so "
            "review before pitching. The address is for "
            "speaking and booking requests.",
            "followers": "unknown",
        },
    },
]


REEL_RULES = lib.ReelRules(
    campaign_topics=[
        (
            r"\b(story|stories|genesis|noah|samson|daniel|babel|supper|david|goliath|"
            r"esther|ruth|serpent|journey|faith)\b",
            "bible-stories",
        ),
        (r"\b(answers?|ask|chat|app|review|testimonial|tool)\b", "ask-the-bible"),
    ],
    default_campaign="ask-the-bible",
    rights=[
        (r"steve harvey|preach", "third-party sermon footage; rights not confirmed"),
        (
            r"controversial|explained #",
            "controversial theology; needs pastor review per market",
        ),
        (
            r"get answers straight from the bible",
            "'Get Answers' template: Canva testimonial card (placeholder persona) over a "
            "copyrighted worship song, no voice to localize",
        ),
    ],
    dated=[
        (
            r"christmas|easter|thanksgiving|new year",
            "seasonal; dated outside its window",
        )
    ],
    # Facts checked by watching the shortlisted clips and reading their captions (13.12.2026).
    verified={
        **{
            video_id: {
                "exclude": "testimonial card claims the app cured a porn addiction: a "
                "therapeutic claim our guardrails (and the brand rules) block"
            }
            for video_id in ("DRLh4dk3dyU", "QOuMsbccyrM")
        },
        **{
            video_id: {
                "speech": False,
                "onscreen_text": True,
                "note": "static testimonial card",
            }
            for video_id in ("UD3SrBkkhJM",)
        },
        "GVKd9JESRGU": {
            "exclude": "suggestive AI imagery (Samson and Delilah): brand-safety risk"
        },
        **{
            video_id: {
                "speech": True,
                "onscreen_text": True,
                "note": f"AI avatar of {who} speaking to camera",
                "campaign": "bible-stories",
                "penalties": [
                    (0.8, "talking face: a dubbed voiceover will not match the lips")
                ],
            }
            for video_id, who in (
                ("JloLgCgebOI", "Queen Esther"),
                ("j2SoOl0D4y4", "Ruth"),
            )
        },
        "XZfz4nznv8w": {
            "speech": True,
            "onscreen_text": True,
            "note": "Tower of Babel, narrated with word-by-word captions",
            "campaign": "bible-stories",
            "penalties": [
                (
                    0.85,
                    "the narrator's face fills most of the clip (lip mismatch after dubbing)",
                )
            ],
        },
        "iUHH-LzuAyU": {
            "exclude": "third-party preacher footage; rights not confirmed"
        },
        **INSPECTED,
    },
    max_per_title=2,
)


def _label(index: int, pick: lib.Pick) -> str:
    title = pick.candidate.title.split("#")[0].strip() or "reel"
    return f"Bible Chat reel {index + 1:02d} — {title[:60]}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--api-url", default=lib.PRODUCTION_API_URL)
    parser.add_argument("--email")
    parser.add_argument("--password")
    parser.add_argument("--yt-dlp", dest="yt_dlp")
    parser.add_argument("--ffmpeg-location")
    parser.add_argument(
        "--refresh-reels", action="store_true", help="list the channels again"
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
        extra_urls=[],
        full_metadata=True,
        rules=REEL_RULES,
        refresh=args.refresh_reels,
    )
    lib.schedule(picks, "2027-01-04", 7, _label)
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
        api, org_id, "How much does Bible Chat Premium cost and is there a free trial?"
    )
    problems = lib.verify(api, org_id, list(campaign_ids.values()))
    lib.write_summary(
        SUMMARY_FILE,
        title="Cont demo Outreacher — Bible Chat",
        api_url=args.api_url,
        email=credentials["email"],
        script="seed_biblechat.py",
        org_lines=[
            "## Ce conține contul",
            "",
            "- **Organizație:** Bible Chat (thebiblechat.com), RO, engleză + 8 limbi, 6 piețe IAB.",
            f"- **Brand:** voce, culori și fonturi de pe site, logo oficial, ghid `{GUIDE_FILE.name}`.",
            f"- **ICP-uri:** {', '.join(icp['name'] for icp in ICPS)}.",
            f"- **Produse (EUR, App Store DE):** {', '.join(p['name'] for p in PRODUCTS)}.",
            f"- **Campanii:** {', '.join(c['name'] for c in CAMPAIGNS)}.",
            f"- **Creatori în bibliotecă (email de business verificat public):** {', '.join(c['display_name'] for c in CREATORS)}.",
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
