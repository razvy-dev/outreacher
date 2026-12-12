import logging
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from curl_cffi.requests import AsyncSession
from sqlmodel import Session

from app.core.exceptions import AppError
from app.modules.creators.models import Creator
from app.modules.creators.repository import CreatorRepository
from app.modules.creators.schemas import (
    CreatorCreate,
    CreatorPublic,
    CreatorSearchResponse,
    CreatorSearchResult,
    CreatorUpdate,
)
from app.modules.icp.enums import Platform
from app.modules.organization.enums import DeletionState
from app.modules.organization.repository import OrganizationRepository
from app.modules.users.models import User

logger = logging.getLogger(__name__)

HTTP_TIMEOUT = 20.0
INSTAGRAM_PROFILE_PAGE = "https://www.instagram.com/{handle}/"
TIKTOK_PROFILE_PAGE = "https://www.tiktok.com/@{handle}"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HANDLE_RE = re.compile(r"[^a-z0-9._]")
DATA_SJS_RE = re.compile(r"<script[^>]*data-sjs[^>]*>(.*?)</script>", re.DOTALL)
TIKTOK_UNIVERSAL_RE = re.compile(
    r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">(.+?)</script>',
    re.DOTALL,
)


def _normalize_handle(query: str) -> str | None:
    """Anonymous fuzzy search is dead on both platforms; resolve exact handles."""
    handle = HANDLE_RE.sub("", query.strip().lower().lstrip("@").replace(" ", ""))
    return handle or None


def _extract_email(text: str | None) -> str | None:
    if not text:
        return None
    match = EMAIL_RE.search(text)
    return match.group(0) if match else None


def _find_key(obj: Any, key: str) -> Any:
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for value in obj.values():
            found = _find_key(value, key)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = _find_key(item, key)
            if found is not None:
                return found
    return None


class CreatorService:
    def __init__(self, session: Session) -> None:
        self.repository = CreatorRepository(session)
        self.organization_repository = OrganizationRepository(session)

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    def create(self, data: CreatorCreate, current_user: User) -> CreatorPublic:
        organization = self._get_active_organization(data.organization_id, current_user)
        if self.repository.find_by_platform(
            organization.id, data.platform.value, data.external_id
        ):
            raise AppError(
                409,
                "creator_already_exists",
                "A creator with this platform and external id already exists.",
            )
        creator = Creator.model_validate(data, from_attributes=True)
        creator.organization_id = organization.id
        saved = self.repository.save(creator)
        return self._to_public(saved)

    def list_for_organization(
        self, organization_id: uuid.UUID, current_user: User
    ) -> list[CreatorPublic]:
        self._get_active_organization(organization_id, current_user)
        return [
            self._to_public(c)
            for c in self.repository.list_for_organization(organization_id)
        ]

    def get(
        self,
        creator_id: uuid.UUID,
        organization_id: uuid.UUID,
        current_user: User,
    ) -> CreatorPublic:
        self._get_active_organization(organization_id, current_user)
        creator = self.repository.get(creator_id)
        if creator is None or creator.organization_id != organization_id:
            raise AppError(404, "creator_not_found", "Creator not found.")
        return self._to_public(creator)

    def update(
        self,
        creator_id: uuid.UUID,
        organization_id: uuid.UUID,
        data: CreatorUpdate,
        current_user: User,
    ) -> CreatorPublic:
        self._get_active_organization(organization_id, current_user)
        creator = self.repository.get(creator_id)
        if creator is None or creator.organization_id != organization_id:
            raise AppError(404, "creator_not_found", "Creator not found.")
        creator.sqlmodel_update(data.model_dump(exclude_unset=True))
        creator.updated_at = datetime.now(UTC)
        saved = self.repository.save(creator)
        return self._to_public(saved)

    def delete(
        self,
        creator_id: uuid.UUID,
        organization_id: uuid.UUID,
        current_user: User,
    ) -> None:
        self._get_active_organization(organization_id, current_user)
        creator = self.repository.get(creator_id)
        if creator is None or creator.organization_id != organization_id:
            raise AppError(404, "creator_not_found", "Creator not found.")
        self.repository.delete(creator)

    # ------------------------------------------------------------------
    # External no-auth search
    # ------------------------------------------------------------------
    async def search(self, query: str) -> CreatorSearchResponse:
        if not query.strip():
            raise AppError(422, "invalid_query", "Search query must not be empty.")
        instagram, tiktok = await self._fetch_both(query)
        return CreatorSearchResponse(
            query=query,
            instagram=instagram,
            tiktok=tiktok,
        )

    async def search_and_save_first(
        self, query: str, organization_id: uuid.UUID, current_user: User
    ) -> CreatorPublic:
        """Fetch both endpoints and persist the first record each returns."""
        self._get_active_organization(organization_id, current_user)
        instagram, tiktok = await self._fetch_both(query)
        candidates = [*instagram[:1], *tiktok[:1]]
        if not candidates:
            raise AppError(
                422,
                "creator_search_no_results",
                "External search returned no results for this query.",
            )
        saved: list[Creator] = []
        skipped = 0
        for result in candidates:
            if (
                self.repository.find_by_platform(
                    organization_id, result.platform.value, result.external_id
                )
                is not None
            ):
                skipped += 1
                continue
            creator = Creator(
                organization_id=organization_id,
                platform=result.platform,
                external_id=result.external_id,
                username=result.username,
                display_name=result.display_name,
                profile_url=result.profile_url,
                avatar_url=result.avatar_url,
                is_verified=result.is_verified,
                followers_count=result.followers_count,
                following_count=result.following_count,
                posts_count=result.posts_count,
                bio=result.bio,
                bio_links=result.bio_links,
                external_url=result.external_url,
                contact_email=result.contact_email,
                raw_profile=result.raw,
                last_fetched_at=datetime.now(UTC),
            )
            saved.append(self.repository.save(creator))
        if not saved:
            raise AppError(
                409,
                "creator_already_exists",
                f"All {skipped} first result(s) already exist for this organization.",
            )
        return self._to_public(saved[0])

    # ------------------------------------------------------------------
    # HTTP plumbing
    #
    # Anonymous search-by-keyword is dead on both platforms as of late 2026:
    # Instagram's topsearch/REST search endpoints return 404, and GraphQL
    # search is hard rate-limited without a login; TikTok's search API is
    # gated behind X-Bogus/X-Gnarly/browser-minted msToken. What still works
    # anonymously is handle resolution + full profile hydration from the
    # server-rendered profile HTML pages, which both platforms ship with
    # embedded JSON payloads. curl_cffi impersonates Chrome's TLS fingerprint,
    # which both platforms require.
    # ------------------------------------------------------------------
    async def _fetch_both(
        self, query: str
    ) -> tuple[list[CreatorSearchResult], list[CreatorSearchResult]]:
        handle = _normalize_handle(query)
        if handle is None:
            return [], []
        async with AsyncSession(impersonate="chrome") as client:
            instagram = await self._fetch_instagram(client, handle)
            tiktok = await self._fetch_tiktok(client, handle)
        return instagram, tiktok

    async def _fetch_instagram(
        self, client: AsyncSession, handle: str
    ) -> list[CreatorSearchResult]:
        import json

        try:
            response = await client.get(
                INSTAGRAM_PROFILE_PAGE.format(handle=handle), timeout=HTTP_TIMEOUT
            )
        except Exception as exc:
            logger.warning("Instagram profile fetch failed: %s", exc)
            return []
        if response.status_code != 200:
            logger.warning(
                "Instagram profile page for %r returned %s",
                handle,
                response.status_code,
            )
            return []
        payload = None
        for script in DATA_SJS_RE.findall(response.text):
            if "xig_user_by_username" in script and "follower_count" in script:
                try:
                    payload = json.loads(script)
                except ValueError:
                    continue
                break
        if payload is None:
            logger.warning("No xig_user_by_username payload for %r", handle)
            return []
        node = _find_key(payload, "xig_user_by_username") or {}
        # Depending on the payload version, xig_user_by_username is either the
        # user object itself or a wrapper around data.user / user.
        if node.get("username"):
            user = node
        else:
            user = (node.get("data") or {}).get("user") or node.get("user")
        if not user or user.get("username") != handle:
            logger.warning("Instagram handle %r not found or mismatch", handle)
            return []
        bio = user.get("biography") or None
        bio_links = [
            {"url": link.get("url"), "title": link.get("title")}
            for link in user.get("bio_links") or []
            if link.get("url")
        ]
        return [
            CreatorSearchResult(
                platform=Platform.INSTAGRAM,
                external_id=str(user.get("pk") or user.get("id") or handle),
                username=user["username"],
                display_name=user.get("full_name") or None,
                profile_url=f"https://www.instagram.com/{user['username']}/",
                avatar_url=user.get("profile_pic_url"),
                is_verified=bool(user.get("is_verified")),
                followers_count=user.get("follower_count"),
                following_count=user.get("following_count"),
                posts_count=user.get("all_media_count"),
                bio=bio,
                bio_links=bio_links,
                contact_email=_extract_email(bio),
                raw=user,
            )
        ]

    async def _fetch_tiktok(
        self, client: AsyncSession, handle: str
    ) -> list[CreatorSearchResult]:
        import json

        try:
            response = await client.get(
                TIKTOK_PROFILE_PAGE.format(handle=handle), timeout=HTTP_TIMEOUT
            )
        except Exception as exc:
            logger.warning("TikTok profile fetch failed: %s", exc)
            return []
        if response.status_code != 200:
            logger.warning(
                "TikTok profile page for %r returned %s", handle, response.status_code
            )
            return []
        match = TIKTOK_UNIVERSAL_RE.search(response.text)
        if not match:
            logger.warning("No universal data payload for TikTok handle %r", handle)
            return []
        try:
            data = json.loads(match.group(1))
        except ValueError:
            logger.warning("TikTok universal data is not valid JSON for %r", handle)
            return []
        detail = (data.get("__DEFAULT_SCOPE__") or {}).get("webapp.user-detail") or {}
        info = detail.get("userInfo") or {}
        user = info.get("user") or {}
        stats = info.get("stats") or {}
        username = user.get("uniqueId")
        if not username or username.lower() != handle:
            logger.warning("TikTok handle %r not found or mismatch", handle)
            return []
        bio = user.get("signature") or None
        bio_link = (user.get("bioLink") or {}).get("link")
        bio_links = [{"url": bio_link, "title": None}] if bio_link else []
        return [
            CreatorSearchResult(
                platform=Platform.TIKTOK,
                external_id=str(user.get("id") or username),
                username=username,
                display_name=user.get("nickname") or None,
                profile_url=f"https://www.tiktok.com/@{username}",
                avatar_url=user.get("avatarLarger") or user.get("avatarMedium"),
                is_verified=bool(user.get("verified")),
                followers_count=stats.get("followerCount"),
                following_count=stats.get("followingCount"),
                posts_count=stats.get("videoCount"),
                bio=bio,
                bio_links=bio_links,
                external_url=bio_link,
                contact_email=_extract_email(bio),
                raw={"user": user, "stats": stats},
            )
        ]

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _get_active_organization(
        self, organization_id: uuid.UUID, current_user: User
    ) -> Any:
        organization = self.organization_repository.get_for_user(
            organization_id, current_user.id
        )
        if organization is None:
            raise AppError(404, "organization_not_found", "Organization not found.")
        if organization.deletion_state != DeletionState.ACTIVE:
            raise AppError(
                409, "organization_not_active", "The organization is not active."
            )
        return organization

    @staticmethod
    def _to_public(creator: Creator) -> CreatorPublic:
        return CreatorPublic.model_validate(creator, from_attributes=True)
