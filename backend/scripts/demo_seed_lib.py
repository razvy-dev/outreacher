"""Shared helpers for the demo-account seeders (``seed_biblechat.py``, ``seed_nibiru.py``).

Everything goes through the public HTTP API, so the data passes the same
validation, storage upload, search indexing and embedding code as a real user.
Standard library only (runs with the macOS system Python 3.9).

Reel selection
--------------
Each seeder lists the organization's own public short videos with ``yt-dlp``
(metrics only), scores every candidate for how well it should come out of our
N01-N26 localization pipeline, keeps the best five and uploads them as shorts.

The score combines:

- **reach** — views, compared with the rest of the same account (log scale);
- **engagement** — (likes + 2×comments + shares + saves) / views;
- **pipeline fit** — length 15-45 s is ideal (the voiceover budget and the
  caption reading speed hold), 10-15 s or 45-60 s is acceptable, more than 90 s
  or less than 8 s is rejected; speech or on-screen text that can be localized
  scores higher than a music-only clip;
- **showcase fit** — how well the localized result shows what the pipeline
  promises (clear static captions or title cards, voiceover over narration,
  music kept, low Aleph cost, sharp 9:16), from facts checked by watching the
  clip; a reel nobody watched yet gets a low default;
- **penalties** — content that would be wrong after localization: expired or
  dated offers, artists from a past edition, replies to a comment, third-party
  celebrities or brands whose rights we do not hold;
- **campaign match** — a clip that names one of the organization's products is
  attached to that campaign and gets a small bonus.

At most ``max_per_title`` picks may share the same title, so the five are not
copies of one ad. Candidate metrics and the selection (with every reason) are
written next to the reels, so a run without ``yt-dlp`` can reuse them.
"""

from __future__ import annotations

import http.cookiejar
import json
import logging
import math
import mimetypes
import re
import shutil
import subprocess
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger("demo_seed")

PRODUCTION_API_URL = "https://outreacher-api.up.railway.app"


# --- HTTP client ------------------------------------------------------------


class ApiError(RuntimeError):
    def __init__(self, status: int, body: str, method: str, path: str) -> None:
        super().__init__(f"{method} {path} -> HTTP {status}: {body[:600]}")
        self.status = status
        self.body = body


class Api:
    """Cookie-session client for ``<base>/api/v1``."""

    def __init__(self, base_url: str) -> None:
        self.base = base_url.rstrip("/") + "/api/v1"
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
        query: dict[str, Any] | None = None,
        timeout: int = 120,
        retries: int = 2,
    ) -> Any:
        url = self.base + path
        if query:
            url += "?" + urllib.parse.urlencode(query, doseq=True)
        headers = {"Accept": "application/json"}
        data: bytes | None = None
        if json_body is not None:
            data = json.dumps(json_body).encode()
            headers["Content-Type"] = "application/json"
        elif form is not None:
            data = urllib.parse.urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif multipart is not None:
            data, headers["Content-Type"] = _encode_multipart(*multipart)
        for attempt in range(retries + 1):
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with self.opener.open(req, timeout=timeout) as response:
                    body = response.read()
                    return json.loads(body) if body else None
            except urllib.error.HTTPError as exc:
                text = exc.read().decode(errors="replace")
                if exc.code in (502, 503, 504) and attempt < retries:
                    time.sleep(3 * (attempt + 1))
                    continue
                raise ApiError(exc.code, text, method, path) from None
            except (urllib.error.URLError, TimeoutError) as exc:
                if attempt < retries:
                    time.sleep(3 * (attempt + 1))
                    continue
                raise ApiError(0, str(exc), method, path) from None
        raise AssertionError("unreachable")

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> Any:
        return self.request("POST", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> Any:
        return self.request("PATCH", path, **kwargs)


def _encode_multipart(
    fields: list[tuple[str, str]], files: list[tuple[str, Path]]
) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts: list[bytes] = []
    for name, value in fields:
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
            + value.encode()
            + b"\r\n"
        )
    for name, path in files:
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix.lower() == ".md":
            mime = "text/markdown"
        parts.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; '
                f'filename="{path.name}"\r\nContent-Type: {mime}\r\n\r\n'
            ).encode()
            + path.read_bytes()
            + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def items(payload: Any) -> list[dict[str, Any]]:
    """List endpoints return ``{"data": [...]}``; some return a bare list."""
    if isinstance(payload, dict):
        return list(payload.get("data") or [])
    return list(payload or [])


def by_name(rows: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    return next((row for row in rows if row.get("name") == name), None)


# --- Credentials ------------------------------------------------------------


def load_credentials(
    path: Path, email: str | None, password: str | None
) -> dict[str, str]:
    """CLI values win; otherwise read the git-ignored ``demo_account.json``."""
    stored: dict[str, str] = {}
    if path.exists():
        stored = json.loads(path.read_text())
    credentials = {
        "email": email or stored.get("email", ""),
        "password": password or stored.get("password", ""),
    }
    if not credentials["email"] or not credentials["password"]:
        raise SystemExit(
            f"No credentials: pass --email/--password or create {path} "
            '({"email": "...", "password": "..."}).'
        )
    if credentials != stored:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(credentials, indent=2) + "\n")
    return credentials


# --- Idempotent "ensure" steps ----------------------------------------------


def ensure_user(api: Api, email: str, password: str, full_name: str) -> None:
    def login() -> None:
        api.post("/login/access-token", form={"username": email, "password": password})

    try:
        login()
        logger.info("✓ Signed in: %s", email)
    except ApiError as exc:
        if exc.status not in (400, 401, 403, 404):
            raise
        api.post(
            "/users/signup",
            json_body={"email": email, "password": password, "full_name": full_name},
        )
        login()
        logger.info("✓ Account created: %s", email)


def ensure_organization(api: Api, organization: dict[str, Any]) -> str:
    existing = by_name(items(api.get("/organizations/")), organization["name"])
    if existing:
        api.patch(f"/organizations/{existing['id']}", json_body=organization)
        logger.info("✓ Organization updated: %s", organization["name"])
        return str(existing["id"])
    created = api.post("/organizations/", json_body=organization)
    logger.info("✓ Organization created: %s", organization["name"])
    return str(created["id"])


def available_market_ids(api: Api, market_ids: list[str]) -> list[str]:
    """Keep only the taxonomy nodes this environment has seeded."""
    found = {
        str(row["id"])
        for row in items(api.get("/markets/lookup", query={"ids": market_ids}))
    }
    missing = [market_id for market_id in market_ids if market_id not in found]
    if missing:
        logger.warning(
            "! %d market id(s) not seeded here, skipped: %s", len(missing), missing
        )
    return [market_id for market_id in market_ids if market_id in found]


def ensure_profile(api: Api, org_id: str, profile: dict[str, Any]) -> None:
    payload = dict(profile, market_ids=available_market_ids(api, profile["market_ids"]))
    try:
        api.get(f"/organizations/{org_id}/profile")
    except ApiError as exc:
        if exc.status != 404:
            raise
        api.post(f"/organizations/{org_id}/profile", json_body=payload)
        logger.info("✓ Profile created (%d markets)", len(payload["market_ids"]))
        return
    api.patch(f"/organizations/{org_id}/profile", json_body=payload)
    logger.info("✓ Profile updated (%d markets)", len(payload["market_ids"]))


def ensure_brand(
    api: Api,
    org_id: str,
    brand: dict[str, Any],
    logo: Path | None,
    guide: Path | None,
) -> None:
    try:
        current = api.get(f"/brands/organization/{org_id}")
    except ApiError as exc:
        if exc.status != 404:
            raise
        current = None
    files: list[tuple[str, Path]] = []
    if logo and logo.exists() and not (current or {}).get("logo_asset_ids"):
        files.append(("logo_files", logo))
    if guide and guide.exists() and not (current or {}).get("brand_guide_asset_id"):
        files.append(("brand_guide_file", guide))
    if current is None:
        api.post(
            "/brands/",
            multipart=(
                [("brand", json.dumps(dict(brand, organization_id=org_id)))],
                files,
            ),
            timeout=300,
        )
        logger.info(
            "✓ Brand created (%s)", ", ".join(p.name for _, p in files) or "no files"
        )
        return
    api.patch(
        f"/brands/{current['id']}",
        multipart=([("brand", json.dumps(brand))], files),
        timeout=300,
    )
    logger.info("✓ Brand updated (new files: %s)", [p.name for _, p in files])


def ensure_icps(api: Api, org_id: str, icps: list[dict[str, Any]]) -> None:
    existing = items(api.get("/icps/", query={"organization_id": org_id}))
    for icp in icps:
        match = by_name(existing, icp["name"])
        if match:
            api.patch(f"/icps/{match['id']}", json_body=icp)
        else:
            api.post("/icps/", json_body=dict(icp, organization_id=org_id))
        logger.info("✓ ICP: %s", icp["name"])


def ensure_products(api: Api, products: list[dict[str, Any]]) -> dict[str, str]:
    existing = items(api.get("/products/"))
    ids: dict[str, str] = {}
    for product in products:
        match = by_name(existing, product["name"])
        if match:
            saved = api.patch(f"/products/{match['id']}", json_body=product)
        else:
            saved = api.post("/products/", json_body=product)
        ids[product["name"]] = str(saved["id"])
        logger.info("✓ Product: %s (€%s)", product["name"], product["price"])
    return ids


def ensure_campaigns(
    api: Api, campaigns: list[dict[str, Any]], product_ids: dict[str, str]
) -> dict[str, str]:
    """``campaigns[i]["products"]`` lists product names; returns key -> campaign id."""
    existing = items(api.get("/campaigns/"))
    ids: dict[str, str] = {}
    for spec in campaigns:
        payload = {k: v for k, v in spec.items() if k not in ("key", "products")}
        payload["product_ids"] = [product_ids[name] for name in spec["products"]]
        match = next(
            (
                row
                for row in existing
                if row.get("name") == spec["name"] and not row.get("source_campaign_id")
            ),
            None,
        )
        if match:
            saved = api.patch(f"/campaigns/{match['id']}", json_body=payload)
        else:
            saved = api.post("/campaigns/", json_body=dict(payload, asset_ids=[]))
        ids[spec["key"]] = str(saved["id"])
        logger.info("✓ Campaign: %s", spec["name"])
    return ids


def ensure_creators(api: Api, org_id: str, creators: list[dict[str, Any]]) -> None:
    """Add or update library creators, matched by (platform, username).

    Every entry is a real creator whose business email was read verbatim on the
    public page in ``raw_profile["email_source_url"]``; nothing is guessed.
    """
    existing = items(api.get("/creators/", query={"organization_id": org_id}))
    for creator in creators:
        match = next(
            (
                row
                for row in existing
                if row.get("platform") == creator["platform"]
                and row.get("username") == creator["username"]
            ),
            None,
        )
        if match:
            update = {
                k: v
                for k, v in creator.items()
                if k not in ("platform", "external_id", "username", "profile_url")
            }
            api.patch(
                f"/creators/{match['id']}",
                query={"organization_id": org_id},
                json_body=update,
            )
        else:
            api.post("/creators/", json_body=dict(creator, organization_id=org_id))
        logger.info(
            "✓ Creator: %s (%s)", creator["display_name"], creator["contact_email"]
        )


def ensure_shorts(
    api: Api,
    picks: list[Pick],
    files: dict[str, Path],
    campaign_ids: dict[str, str],
) -> None:
    """Upload each picked reel to its campaign once; fix name/date on re-runs."""
    for pick in picks:
        campaign_id = campaign_ids[pick.campaign]
        current = items(api.get("/shorts/", query={"campaign_id": campaign_id}))
        match = next(
            (s for s in current if pick.candidate.id in (s.get("name") or "")), None
        )
        if match:
            api.patch(
                f"/shorts/{match['id']}",
                json_body={"name": pick.short_name, "date": pick.date},
            )
            logger.info("✓ Short already uploaded: %s", pick.short_name)
            continue
        api.post(
            "/shorts/",
            multipart=(
                [
                    ("campaign_id", campaign_id),
                    ("name", pick.short_name),
                    ("date", pick.date),
                ],
                [("file", files[pick.candidate.id])],
            ),
            timeout=900,
        )
        logger.info("✓ Short uploaded: %s → %s", pick.short_name, pick.campaign)


def reindex_search(api: Api) -> None:
    try:
        api.post("/search/reindex", timeout=300)
        logger.info("✓ Search reindexed")
    except ApiError as exc:
        logger.warning(
            "! Search reindex failed (%s); search may lag behind", exc.status
        )


def refresh_embeddings(api: Api, org_id: str, probe_question: str) -> dict[str, Any]:
    """Rebuild the organization knowledge index (chunks + OpenAI embeddings).

    Interest-role embeddings are global and admin-only; they are refreshed too
    when the account happens to be a superuser.
    """
    status: dict[str, Any] = {}
    for attempt in range(6):
        try:
            status = api.post(f"/organizations/{org_id}/knowledge/refresh", timeout=900)
            break
        except ApiError as exc:
            # The brand guide must finish processing before the index can be built.
            if exc.status == 409 and attempt < 5:
                logger.info("… knowledge not ready (%s), retrying", exc.body[:120])
                time.sleep(10)
                continue
            raise
    logger.info(
        "✓ Knowledge index: %s, %s sources, %s passages embedded",
        status.get("status"),
        status.get("source_count"),
        status.get("passage_count"),
    )
    try:
        roles = api.post("/interests/roles/embeddings/refresh", timeout=900)
        logger.info("✓ Interest-role embeddings: %s", roles)
    except ApiError as exc:
        if exc.status not in (401, 403):
            raise
        logger.info("· Interest-role embeddings are admin-only; skipped")
    hits = api.post(
        f"/organizations/{org_id}/knowledge/search",
        json_body={"question": probe_question},
        timeout=120,
    )
    citations = (hits or {}).get("citations") or []
    logger.info(
        "✓ Embedding search probe: %d citation(s) for %r",
        len(citations),
        probe_question,
    )
    return status


def wait_for_shorts(
    api: Api, campaign_ids: list[str], timeout_s: int = 600
) -> list[dict[str, Any]]:
    deadline = time.time() + timeout_s
    while True:
        shorts = [
            short
            for campaign_id in campaign_ids
            for short in items(api.get("/shorts/", query={"campaign_id": campaign_id}))
        ]
        pending = [
            s for s in shorts if s.get("processing_status") not in ("ready", "failed")
        ]
        if not pending or time.time() > deadline:
            return shorts
        time.sleep(5)


def verify(api: Api, org_id: str, campaign_ids: list[str]) -> list[str]:
    """Return a list of problems; empty means the account is demo-ready."""
    problems: list[str] = []
    onboarding = api.get("/onboarding/status")
    if not onboarding.get("is_complete"):
        problems.append(
            f"onboarding incomplete (next step: {onboarding.get('next_step')})"
        )
    knowledge = api.get(f"/organizations/{org_id}/knowledge")
    if knowledge.get("status") != "ready" or not knowledge.get("passage_count"):
        problems.append(f"knowledge index not ready: {knowledge}")
    shorts = wait_for_shorts(api, campaign_ids)
    for short in shorts:
        if short.get("processing_status") != "ready":
            problems.append(
                f"short {short['name']!r} is {short.get('processing_status')}"
            )
            continue
        url = api.get(f"/shorts/{short['id']}/url").get("url")
        try:
            req = urllib.request.Request(url, headers={"Range": "bytes=0-15"})
            with urllib.request.urlopen(req, timeout=60) as response:
                mime = response.headers.get("Content-Type", "")
        except urllib.error.URLError as exc:
            problems.append(f"short {short['name']!r}: signed URL failed ({exc})")
            continue
        if "video" not in mime:
            problems.append(f"short {short['name']!r}: signed URL serves {mime!r}")
    logger.info(
        "✓ Verify: onboarding=%s, knowledge=%s/%s passages, shorts ready=%d/%d",
        onboarding.get("is_complete"),
        knowledge.get("status"),
        knowledge.get("passage_count"),
        sum(1 for s in shorts if s.get("processing_status") == "ready"),
        len(shorts),
    )
    return problems


def download_file(url: str, dest: Path) -> Path | None:
    if dest.exists():
        return dest
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as response:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(response.read())
        return dest
    except urllib.error.URLError as exc:
        logger.warning("! Could not download %s: %s", url, exc)
        return None


# --- Reel discovery and selection -------------------------------------------


@dataclass
class Candidate:
    id: str
    url: str
    platform: str
    title: str
    description: str = ""
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    duration: float = 0.0
    upload_date: str = ""
    speech: bool | None = None  # None = unknown from metadata


@dataclass
class Pick:
    candidate: Candidate
    score: float
    campaign: str
    reasons: list[str]
    short_name: str = ""
    date: str = ""


@dataclass
class ReelRules:
    """Per-organization knobs for :func:`select_reels`."""

    # (regex, campaign key): first match decides the campaign.
    campaign_topics: list[tuple[str, str]]
    default_campaign: str
    # Each list: (regex, human reason). A match multiplies the score by the factor.
    dated: list[tuple[str, str]] = field(default_factory=list)
    past_edition: list[tuple[str, str]] = field(default_factory=list)
    rights: list[tuple[str, str]] = field(default_factory=list)
    # Facts checked by watching the clip: {id: {"speech": bool, "onscreen_text": bool,
    # "note": str, "exclude": str, "campaign": key, "penalties": [(factor, reason)],
    # "ignore": ["dated" | "past_edition" | "rights"],
    # "ignore_reason": {category: wording}, "text_type": "title_cards" |
    # "static_caption" | "mixed" | "word_group_subtitles" | "none", "voice": "narration" |
    # "none" | "unknown" | "singing" | "dialogue" | "face_to_camera", "music": bool,
    # "aleph_credits": estimate, "resolution": (width, height), "showcase": 0-10}} —
    # "ignore" skips a keyword penalty that matched only the post caption, not what the
    # video shows; the text_type..showcase keys feed the showcase-fit term of the score.
    verified: dict[str, dict[str, Any]] = field(default_factory=dict)
    max_per_title: int = 2
    count: int = 5


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def find_yt_dlp(explicit: str | None) -> str | None:
    if explicit:
        return explicit
    return shutil.which("yt-dlp")


def _run_yt_dlp(yt_dlp: str, args: list[str], timeout: int = 900) -> str:
    result = subprocess.run(
        [yt_dlp, "--no-warnings", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode != 0 and not result.stdout.strip():
        raise RuntimeError(result.stderr.strip()[-500:])
    return result.stdout


def _candidate(info: dict[str, Any], platform: str, url: str) -> Candidate:
    captions = info.get("automatic_captions") or {}
    speech: bool | None = None
    if platform == "youtube" and "formats" in info:
        speech = bool(captions)
    upload = info.get("upload_date") or ""
    if not upload and info.get("timestamp"):
        upload = time.strftime("%Y%m%d", time.gmtime(info["timestamp"]))
    return Candidate(
        id=str(info["id"]),
        url=url,
        platform=platform,
        title=(info.get("title") or "").strip(),
        description=(info.get("description") or "").strip()[:500],
        views=int(info.get("view_count") or 0),
        likes=int(info.get("like_count") or 0),
        comments=int(info.get("comment_count") or 0),
        shares=int(info.get("repost_count") or 0),
        saves=int(info.get("save_count") or 0),
        duration=float(info.get("duration") or 0),
        upload_date=upload,
        speech=speech,
    )


def discover_candidates(
    yt_dlp: str,
    feeds: list[tuple[str, str, int]],
    extra_urls: list[tuple[str, str]],
    full_metadata: bool,
) -> list[Candidate]:
    """List candidates from account feeds (``(platform, url, limit)``) and extra URLs.

    ``full_metadata`` fetches every video's page (needed on YouTube, where the
    feed listing carries no view counts or captions); TikTok feeds already
    include the metrics.
    """
    found: dict[str, Candidate] = {}
    for platform, feed_url, limit in feeds:
        logger.info("… listing %s (up to %d videos)", feed_url, limit)
        if full_metadata:
            args = [
                "--ignore-errors",
                "--skip-download",
                "-j",
                "--playlist-end",
                str(limit),
            ]
        else:
            args = ["--flat-playlist", "-J", "--playlist-end", str(limit)]
        try:
            output = _run_yt_dlp(yt_dlp, [*args, feed_url], timeout=1800)
        except RuntimeError as exc:
            logger.warning("! Could not list %s: %s", feed_url, exc)
            continue
        if full_metadata:
            entries = [json.loads(line) for line in output.splitlines() if line.strip()]
        else:
            entries = json.loads(output).get("entries") or []
        for entry in entries:
            url = entry.get("webpage_url") or entry.get("url") or ""
            if platform == "tiktok" and "/video/" not in url:
                url = f"{feed_url.rstrip('/')}/video/{entry['id']}"
            if platform == "youtube":
                url = f"https://www.youtube.com/shorts/{entry['id']}"
            found[str(entry["id"])] = _candidate(entry, platform, url)
    for platform, url in extra_urls:
        try:
            info = json.loads(
                _run_yt_dlp(yt_dlp, ["--skip-download", "-j", url], timeout=180)
            )
        except (RuntimeError, ValueError) as exc:
            logger.warning("! Skipped %s: %s", url, exc)
            continue
        found[str(info["id"])] = _candidate(info, platform, url)
    logger.info("✓ %d candidate reels found", len(found))
    return list(found.values())


def _duration_fit(seconds: float) -> tuple[float, str]:
    if seconds < 8 or seconds > 90:
        return 0.0, f"{seconds:.0f}s is outside the 8-90 s the pipeline can rework"
    if 15 <= seconds <= 45:
        return 1.0, f"{seconds:.0f}s, inside the 15-45 s sweet spot"
    if 10 <= seconds < 15 or 45 < seconds <= 60:
        return 0.7, f"{seconds:.0f}s, acceptable length"
    return 0.4, f"{seconds:.0f}s, long or short for a localized voiceover"


_TEXT_FIT = {
    "title_cards": 1.0,
    "static_caption": 0.9,
    "mixed": 0.6,
    "word_group_subtitles": 0.2,
    "none": 0.0,
}
_VOICE_FIT = {
    "narration": 1.0,
    "none": 0.8,
    "unknown": 0.5,
    "singing": 0.35,
    "dialogue": 0.2,
    "face_to_camera": 0.1,
}
# Showcase fit of a reel nobody watched yet: below any reel verified as a good fit.
UNVERIFIED_SHOWCASE_FIT = 0.3


def _cost_fit(credits: float) -> float:
    if credits <= 250:
        return 1.0
    if credits <= 450:
        return 0.8
    if credits <= 800:
        return 0.5
    if credits <= 1300:
        return 0.25
    return 0.1


def _resolution_fit(resolution: Any) -> float:
    if not resolution:
        return 0.7
    width, height = int(resolution[0]), int(resolution[1])
    short_side = min(width, height)
    value = 1.0 if short_side >= 1080 else 0.7 if short_side >= 720 else 0.4
    if height < width * 1.6:  # not a vertical 9:16 frame (4:5, 2:3, landscape)
        value *= 0.6
    return value


def _showcase_fit(verified: dict[str, Any]) -> tuple[float, str]:
    """How well the localized result shows what the pipeline promises (0-1)."""
    if "text_type" not in verified:
        return UNVERIFIED_SHOWCASE_FIT, "not watched yet: showcase fit unverified"
    text_type = verified["text_type"]
    voice = verified.get("voice", "unknown")
    credits = float(verified.get("aleph_credits", 0))
    value = (
        0.30 * _TEXT_FIT.get(text_type, 0.5)
        + 0.15 * _VOICE_FIT.get(voice, 0.5)
        + 0.20 * _cost_fit(credits)
        + 0.10 * _resolution_fit(verified.get("resolution"))
        + 0.25 * min(max(float(verified.get("showcase", 5)), 0.0), 10.0) / 10
    )
    resolution = verified.get("resolution")
    size = f", {resolution[0]}x{resolution[1]}" if resolution else ""
    return round(value, 4), (
        f"showcase fit {value:.2f}: text {text_type}, voice {voice}, "
        f"~{credits:.0f} Aleph credits{size}"
    )


def score_candidate(
    candidate: Candidate, rules: ReelRules, max_log_views: float
) -> tuple[float, list[str], str | None, str]:
    """Return (score, reasons, rejection, campaign key)."""
    verified = rules.verified.get(candidate.id, {})
    if verified.get("exclude"):
        return 0.0, [], verified["exclude"], rules.default_campaign
    text = _plain(f"{candidate.title} {candidate.description}")
    reasons: list[str] = []

    fit, fit_reason = _duration_fit(candidate.duration)
    if fit == 0:
        return 0.0, [], fit_reason, rules.default_campaign
    reasons.append(fit_reason)

    speech = verified.get("speech", candidate.speech)
    onscreen = verified.get("onscreen_text")
    if speech or onscreen:
        localizable = 1.0
        what = " and ".join(
            label
            for label, flag in (("speech", speech), ("on-screen text", onscreen))
            if flag
        )
        reasons.append(f"has {what} to localize")
    elif speech is False and onscreen is False:
        localizable = 0.35
        reasons.append("music only: little to localize")
    else:
        localizable = 0.7

    views_score = (
        math.log10(candidate.views + 1) / max_log_views if max_log_views else 0
    )
    interactions = (
        candidate.likes + 2 * candidate.comments + candidate.shares + candidate.saves
    )
    rate = interactions / candidate.views if candidate.views else 0.0
    # 12 % interactions per view counts as top; a rate measured on a few hundred
    # views is noise, so it is trusted in proportion to the audience size.
    engagement = min(rate / 0.12, 1.0) * candidate.views / (candidate.views + 1000)
    reasons.append(f"{candidate.views:,} views, {rate:.1%} engagement")

    showcase, showcase_reason = _showcase_fit(verified)
    reasons.append(showcase_reason)
    # The demo has to look right after localization, so what the pipeline can
    # deliver on this clip weighs more than reach.
    score = (
        0.20 * views_score
        + 0.10 * engagement
        + 0.15 * fit * localizable
        + 0.55 * showcase
    )
    ignored = set(verified.get("ignore", []))
    ignore_reasons = verified.get("ignore_reason", {})
    for category, patterns, factor in (
        ("dated", rules.dated, 0.3),
        ("past_edition", rules.past_edition, 0.35),
        ("rights", rules.rights, 0.25),
    ):
        if category in ignored:
            reasons.append(
                ignore_reasons.get(category)
                or f"{category} wording is only in the post caption, not in the video"
            )
            continue
        for pattern, why in patterns:
            if re.search(pattern, text):
                score *= factor
                reasons.append(f"penalty: {why}")
                break

    for factor, why in verified.get("penalties", []):
        score *= factor
        reasons.append(f"penalty: {why}")

    campaign = verified.get("campaign") or rules.default_campaign
    for pattern, key in [] if verified.get("campaign") else rules.campaign_topics:
        if re.search(pattern, text):
            campaign = key
            score += 0.05
            reasons.append(f"names the product → campaign '{key}'")
            break
    if verified.get("note"):
        reasons.append(f"checked: {verified['note']}")
    return round(score, 4), reasons, None, campaign


def select_reels(
    candidates: list[Candidate], rules: ReelRules
) -> tuple[list[Pick], list[dict[str, Any]]]:
    """Score all candidates; return the picks and the full ranked table."""
    max_log = max((math.log10(c.views + 1) for c in candidates), default=0.0)
    table: list[dict[str, Any]] = []
    for candidate in candidates:
        score, reasons, rejected, campaign = score_candidate(candidate, rules, max_log)
        table.append(
            {
                "candidate": candidate,
                "score": score,
                "reasons": reasons,
                "rejected": rejected,
                "campaign": campaign,
            }
        )
    table.sort(key=lambda row: -row["score"])
    picks: list[Pick] = []
    per_title: dict[str, int] = {}
    for row in table:
        if row["rejected"] or len(picks) >= rules.count:
            continue
        # The first five words identify an ad format ("get answers straight from the").
        words = re.sub(r"[^a-z0-9]+", " ", _plain(row["candidate"].title)).split()
        title_key = " ".join(words[:5]) or row["candidate"].id
        if per_title.get(title_key, 0) >= rules.max_per_title:
            row["rejected"] = "same title as an earlier pick"
            continue
        per_title[title_key] = per_title.get(title_key, 0) + 1
        picks.append(
            Pick(row["candidate"], row["score"], row["campaign"], row["reasons"])
        )
    return picks, table


def save_selection(
    path: Path,
    candidates: list[Candidate],
    picks: list[Pick],
    table: list[dict[str, Any]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "candidates": [asdict(c) for c in candidates],
                "picks": [
                    {
                        "id": p.candidate.id,
                        "url": p.candidate.url,
                        "score": p.score,
                        "campaign": p.campaign,
                        "reasons": p.reasons,
                    }
                    for p in picks
                ],
                "ranking": [
                    {
                        "id": row["candidate"].id,
                        "title": row["candidate"].title[:120],
                        "score": row["score"],
                        "rejected": row["rejected"],
                    }
                    for row in table[:40]
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )


def load_selection(path: Path) -> list[Candidate]:
    data = json.loads(path.read_text())
    return [Candidate(**row) for row in data["candidates"]]


def download_reels(
    yt_dlp: str | None,
    picks: list[Pick],
    dest: Path,
    ffmpeg_location: str | None,
) -> dict[str, Path]:
    """Download each pick as an H.264/AAC MP4 (cached by video id)."""
    dest.mkdir(parents=True, exist_ok=True)
    files: dict[str, Path] = {}
    for pick in picks:
        existing = sorted(dest.glob(f"*{pick.candidate.id}*.mp4"))
        if existing:
            files[pick.candidate.id] = existing[0]
            continue
        if not yt_dlp:
            raise SystemExit(
                f"Reel {pick.candidate.url} is not in {dest} and yt-dlp is not available "
                "(install it or pass --yt-dlp)."
            )
        has_ffmpeg = bool(ffmpeg_location or shutil.which("ffmpeg"))
        if pick.candidate.platform == "tiktok":
            fmt = "b[vcodec^=h264]/b[vcodec^=avc1]/b"
        elif has_ffmpeg:
            fmt = "bv*[vcodec^=avc1][height<=1920]+ba[ext=m4a]/b[ext=mp4]/b"
        else:
            # YouTube serves separate video and audio streams; merging needs ffmpeg.
            raise SystemExit(
                f"{pick.candidate.url} needs ffmpeg to merge video and audio: install "
                "ffmpeg or pass --ffmpeg-location (pip install imageio-ffmpeg gives one)."
            )
        args = [
            "-f",
            fmt,
            "--merge-output-format",
            "mp4",
            "-o",
            str(dest / f"{pick.candidate.platform}_%(id)s.%(ext)s"),
        ]
        if ffmpeg_location:
            args += ["--ffmpeg-location", ffmpeg_location]
        logger.info("… downloading %s", pick.candidate.url)
        _run_yt_dlp(yt_dlp, [*args, pick.candidate.url], timeout=600)
        downloaded = sorted(dest.glob(f"*{pick.candidate.id}*.mp4"))
        if not downloaded:
            raise SystemExit(f"Download produced no MP4 for {pick.candidate.url}")
        files[pick.candidate.id] = downloaded[0]
    return files


def choose_reels(
    *,
    yt_dlp: str | None,
    selection_file: Path,
    feeds: list[tuple[str, str, int]],
    extra_urls: list[tuple[str, str]],
    full_metadata: bool,
    rules: ReelRules,
    refresh: bool,
) -> list[Pick]:
    """Discover (or reuse cached) candidates, score them and return the top picks."""
    candidates: list[Candidate] = []
    if selection_file.exists() and not refresh:
        candidates = load_selection(selection_file)
        logger.info(
            "✓ Reusing %d cached candidates from %s",
            len(candidates),
            selection_file.name,
        )
    elif yt_dlp:
        candidates = discover_candidates(yt_dlp, feeds, extra_urls, full_metadata)
    elif selection_file.exists():
        candidates = load_selection(selection_file)
    else:
        raise SystemExit("No cached reel candidates and yt-dlp is not available.")
    picks, table = select_reels(candidates, rules)
    save_selection(selection_file, candidates, picks, table)
    for rank, pick in enumerate(picks, 1):
        logger.info(
            "  #%d %.3f %s [%s] %s",
            rank,
            pick.score,
            pick.candidate.url,
            pick.campaign,
            pick.candidate.title[:60],
        )
    return picks


def schedule(
    picks: list[Pick],
    first_day: str,
    every_days: int,
    label: Callable[[int, Pick], str],
) -> None:
    """Give each pick a posting date and a short name that carries its video id."""
    start = time.strptime(first_day, "%Y-%m-%d")
    base = time.mktime(start)
    for index, pick in enumerate(picks):
        day = time.strftime(
            "%Y-%m-%d", time.localtime(base + index * every_days * 86400 + 43200)
        )
        pick.date = f"{day}T12:00:00Z"
        pick.short_name = f"{label(index, pick)} · {pick.candidate.id}"


def write_summary(
    path: Path,
    *,
    title: str,
    api_url: str,
    email: str,
    script: str,
    org_lines: list[str],
    picks: list[Pick],
    knowledge: dict[str, Any],
    problems: list[str],
) -> None:
    lines = [
        f"# {title}",
        "",
        f"Generat de `backend/scripts/{script}` "
        f"({time.strftime('%Y-%m-%d %H:%M')}). Parola este în "
        "`demo_assets/<org>/demo_account.json` (git-ignored).",
        "",
        f"- **API:** {api_url}",
        f"- **Email:** `{email}`",
        f"- **Knowledge / embeddings:** {knowledge.get('status')}, "
        f"{knowledge.get('source_count')} surse, {knowledge.get('passage_count')} pasaje",
        "",
        *org_lines,
        "",
        "## Reel-urile alese (top 5)",
        "",
        "| # | Scor | Campanie | Reel | De ce |",
        "|---|---|---|---|---|",
    ]
    for rank, pick in enumerate(picks, 1):
        why = "; ".join(pick.reasons).replace("|", "/")
        lines.append(
            f"| {rank} | {pick.score:.3f} | {pick.campaign} | [{pick.candidate.title[:50] or pick.candidate.id}]"
            f"({pick.candidate.url}) | {why} |"
        )
    lines += ["", "## Verificare", ""]
    lines += [f"- ⚠ {problem}" for problem in problems] or ["- Totul OK."]
    path.write_text("\n".join(lines) + "\n")
