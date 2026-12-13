"""Link analog candidates to the existing creator library without duplicates.

Discovery only does a read-only match; a row is created on the explicit
"Save to library" action. Existing rows are never overwritten (contact email is
filled only when empty). The Instagram/TikTok lookup in ``creators/service.py``
is intentionally not used.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.modules.creator_analogs.constants import CATEGORY_LABELS
from app.modules.creator_analogs.email_rules import name_in_text
from app.modules.creator_analogs.schemas import CreatorCandidate
from app.modules.creators.models import Creator
from app.modules.creators.repository import CreatorRepository
from app.modules.icp.enums import Platform

_KNOWN = {
    "instagram": Platform.INSTAGRAM,
    "tiktok": Platform.TIKTOK,
    "youtube": Platform.YOUTUBE,
    "facebook": Platform.FACEBOOK,
}


class CreatorLibraryLinker:
    def __init__(self, session: Session) -> None:
        self.repository = CreatorRepository(session)

    @staticmethod
    def _handles(candidate: CreatorCandidate) -> list[tuple[Platform, str]]:
        return [
            (_KNOWN[link.platform], link.handle)
            for link in candidate.profile_urls
            if link.platform in _KNOWN and link.handle
        ]

    @staticmethod
    def _names_candidate(row: Creator, candidate: CreatorCandidate) -> bool:
        """A shared agency address or page must not merge two different people."""
        return name_in_text(candidate.name, f"{row.display_name or ''} {row.username}")

    def find_existing(
        self, organization_id: uuid.UUID, candidate: CreatorCandidate
    ) -> Creator | None:
        handles = self._handles(candidate)
        repo = self.repository
        for platform, handle in handles:
            if found := repo.find_by_platform(organization_id, platform, handle):
                return found
        analog_key = f"analog:{candidate.candidate_id}"
        if found := repo.find_by_platform(organization_id, Platform.OTHER, analog_key):
            return found
        for platform, handle in handles:
            if found := repo.find_by_username(organization_id, platform, handle):
                return found
        if (
            found := repo.find_by_contact_email(
                organization_id, candidate.contact.email
            )
        ) and self._names_candidate(found, candidate):
            return found
        urls = [link.url for link in candidate.profile_urls]
        if candidate.official_url:
            urls.append(candidate.official_url)
        for url in urls:
            if (
                found := repo.find_by_profile_url(organization_id, url)
            ) and self._names_candidate(found, candidate):
                return found
        return None

    def link(
        self,
        organization_id: uuid.UUID,
        run_id: uuid.UUID,
        candidate: CreatorCandidate,
    ) -> tuple[Creator, bool]:
        """Return (creator, already_existed); create only when nothing matches."""
        existing = self.find_existing(organization_id, candidate)
        if existing is not None:
            if not existing.contact_email:
                existing.contact_email = candidate.contact.email
                existing.updated_at = datetime.now(UTC)
                self.repository.save(existing)
            return existing, True
        handles = self._handles(candidate)
        if handles:
            platform, handle = handles[0]
            external_id, username = handle, handle
        else:
            platform = Platform.OTHER
            external_id = f"analog:{candidate.candidate_id}"
            username = candidate.name
        profile_url = (
            candidate.profile_urls[0].url
            if candidate.profile_urls
            else candidate.official_url or candidate.contact.source_url
        )
        creator = Creator(
            organization_id=organization_id,
            platform=platform,
            external_id=external_id[:128],
            username=username[:128],
            display_name=candidate.name[:255],
            profile_url=profile_url[:2048],
            external_url=candidate.official_url,
            category_name=CATEGORY_LABELS[candidate.category][:128],
            contact_email=candidate.contact.email,
            raw_profile={
                "source": "creator_analogs",
                "run_id": str(run_id),
                "candidate_id": candidate.candidate_id,
                "email_source_url": candidate.contact.source_url,
                "evidence_urls": [candidate.contact.source_url]
                + [link.url for link in candidate.profile_urls],
            },
        )
        try:
            return self.repository.save(creator), False
        except IntegrityError:
            self.repository.rollback()
            found = self.find_existing(organization_id, candidate)
            if found is None:
                raise
            return found, True
