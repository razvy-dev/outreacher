"""API and artifact contracts for M6 source-creator analogs, fit scoring, and outreach drafts."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field as PydanticField
from sqlmodel import SQLModel

from app.modules.icp.enums import Platform

CreatorAnalogCategory = Literal[
    "singer_musician",
    "youtuber",
    "other_public_figure",
]
SourceRoleCategory = Literal[
    "singer_musician",
    "youtuber",
    "other_public_figure",
    "unknown",
]
SourceRoleStatus = Literal["proposed", "confirmed", "unknown"]
CandidateDiscoveryStatus = Literal["ok", "insufficient_evidence", "unavailable"]
PaidUgcSuitability = Literal["suitable", "unsuitable", "unknown"]
PopularityStatus = Literal["evidenced", "unknown"]
OutreachDraftStatus = Literal["draft", "approved", "rejected"]

CREATOR_ANALOG_CATEGORIES: tuple[CreatorAnalogCategory, ...] = (
    "singer_musician",
    "youtuber",
    "other_public_figure",
)

ANALOGY_DISCLAIMER = (
    "Recommended creators are possible target-market analogs based on cited "
    "public evidence, not exact equivalents to the source creator."
)
OUTREACH_REVIEW_NOTE = (
    "Drafts are for human review only. No email or direct-message sending "
    "capability exists in Outreacher."
)


class SourceRoleEvidenceItem(SQLModel):
    source_label: str
    excerpt: str
    source_record_id: str | None = None
    url: str | None = None


class SourceCreatorRolePayload(SQLModel):
    schema_version: str = "1"
    creator_name: str | None = None
    creator_handle: str | None = None
    proposed_role: str | None = None
    role_category: SourceRoleCategory = "unknown"
    role_summary: str
    evidence: list[SourceRoleEvidenceItem] = PydanticField(default_factory=list)
    unknown_reason: str | None = None
    status: SourceRoleStatus = "proposed"
    confirmed_by_user_id: uuid.UUID | None = None
    confirmed_at: datetime | None = None
    confirmation_note: str | None = None


class SourceCreatorRoleConfirmRequest(SQLModel):
    creator_name: str | None = PydanticField(default=None, max_length=255)
    creator_handle: str | None = PydanticField(default=None, max_length=128)
    proposed_role: str = PydanticField(min_length=2, max_length=255)
    role_category: SourceRoleCategory = "other_public_figure"
    role_summary: str = PydanticField(min_length=5, max_length=2000)
    confirmation_note: str | None = PydanticField(default=None, max_length=1000)


class CandidateEvidenceItem(SQLModel):
    source_record_id: str
    url: str
    title: str
    publisher: str
    excerpt: str


class TargetCountryPopularity(SQLModel):
    status: PopularityStatus = "unknown"
    summary: str | None = None
    evidence_urls: list[str] = PydanticField(default_factory=list)
    unknown_reason: str | None = (
        "No public evidence verified popularity specifically in the target country."
    )


class CreatorCandidateItem(SQLModel):
    candidate_id: str
    category: CreatorAnalogCategory
    display_name: str
    handle: str
    platform: Platform
    profile_url: str
    work_email: str
    email_source_url: str
    email_source_excerpt: str | None = None
    followers_count: int | None = None
    followers_source_url: str | None = None
    target_country_popularity: TargetCountryPopularity = PydanticField(
        default_factory=TargetCountryPopularity
    )
    source_role_fit_notes: str
    paid_ugc_suitability: PaidUgcSuitability = "unknown"
    paid_ugc_basis: str | None = None
    evidence_source_record_ids: list[str] = PydanticField(default_factory=list)
    evidence_items: list[CandidateEvidenceItem] = PydanticField(default_factory=list)
    linked_creator_id: uuid.UUID | None = None
    source_origin: Literal["public_search", "manual"] = "public_search"


class CreatorCategoryGroup(SQLModel):
    category: CreatorAnalogCategory
    label: str
    candidates: list[CreatorCandidateItem] = PydanticField(default_factory=list)


class CreatorCandidatesPayload(SQLModel):
    schema_version: str = "1"
    status: CandidateDiscoveryStatus
    status_reason: str
    minimum_required: int = 3
    total_eligible: int = 0
    filtered_missing_email_count: int = 0
    access_limitations: list[str] = PydanticField(default_factory=list)
    analogy_disclaimer: str = ANALOGY_DISCLAIMER
    categories: list[CreatorCategoryGroup] = PydanticField(default_factory=list)


class CreatorScoreComponent(SQLModel):
    score: Literal[0, 1, 2] | None = None
    reason: str
    evidence_ids: list[str] = PydanticField(default_factory=list)
    unknown_reason: str | None = None


class CreatorScoreEntry(SQLModel):
    candidate_id: str
    category: CreatorAnalogCategory
    display_name: str
    handle: str
    source_role_fit: CreatorScoreComponent
    content_style: CreatorScoreComponent
    follower_count: CreatorScoreComponent
    target_country_popularity: CreatorScoreComponent
    brand_safety: CreatorScoreComponent
    total_score: int = 0
    known_components_count: int = 0


class CreatorScoreCategoryGroup(SQLModel):
    category: CreatorAnalogCategory
    label: str
    scores: list[CreatorScoreEntry] = PydanticField(default_factory=list)


class CreatorScoresPayload(SQLModel):
    schema_version: str = "1"
    analogy_disclaimer: str = ANALOGY_DISCLAIMER
    categories: list[CreatorScoreCategoryGroup] = PydanticField(default_factory=list)


class CreatorDiscoverRequest(SQLModel):
    max_candidates_per_category: int = PydanticField(default=4, ge=1, le=8)


class ManualCreatorCandidateRequest(SQLModel):
    category: CreatorAnalogCategory
    display_name: str = PydanticField(min_length=1, max_length=255)
    handle: str = PydanticField(min_length=1, max_length=128)
    platform: Platform = Platform.OTHER
    profile_url: str = PydanticField(min_length=8, max_length=2048)
    work_email: str = PydanticField(min_length=5, max_length=320)
    email_source_url: str = PydanticField(min_length=8, max_length=2048)
    email_source_excerpt: str | None = PydanticField(default=None, max_length=500)
    followers_count: int | None = PydanticField(default=None, ge=0)
    followers_source_url: str | None = PydanticField(default=None, max_length=2048)
    local_popularity_summary: str | None = PydanticField(default=None, max_length=1000)
    local_popularity_source_url: str | None = PydanticField(
        default=None, max_length=2048
    )
    source_role_fit_notes: str = PydanticField(min_length=5, max_length=1000)


class OutreachDraftItem(SQLModel):
    draft_id: str
    candidate_id: str
    candidate_name: str
    category: CreatorAnalogCategory
    work_email: str
    email_source_url: str
    target_language: str
    subject: str
    body: str
    requested_deliverables: list[str] = PydanticField(default_factory=list)
    paid_usage_rights_terms: str
    personalization_evidence_ids: list[str] = PydanticField(default_factory=list)
    status: OutreachDraftStatus = "draft"
    version: int = 1
    decided_by_user_id: uuid.UUID | None = None
    decided_at: datetime | None = None
    decision_note: str | None = None


class OutreachDraftsPayload(SQLModel):
    schema_version: str = "1"
    send_capability_enabled: bool = False
    review_note: str = OUTREACH_REVIEW_NOTE
    drafts: list[OutreachDraftItem] = PydanticField(default_factory=list)


class GenerateOutreachDraftsRequest(SQLModel):
    candidate_ids: list[str] | None = None


class OutreachDraftUpdateRequest(SQLModel):
    subject: str | None = PydanticField(default=None, min_length=1, max_length=300)
    body: str | None = PydanticField(default=None, min_length=1, max_length=6000)
    requested_deliverables: list[str] | None = None
    paid_usage_rights_terms: str | None = PydanticField(
        default=None, min_length=1, max_length=2000
    )
    status: OutreachDraftStatus | None = None
    decision_note: str | None = PydanticField(default=None, max_length=1000)


class LinkCreatorLibraryResponse(SQLModel):
    candidate_id: str
    creator_id: uuid.UUID
    already_existed: bool


class CreatorAnalogsOverview(SQLModel):
    run_id: uuid.UUID
    campaign_id: uuid.UUID
    country_code: str
    target_language_code: str | None = None
    source_role: SourceCreatorRolePayload | None = None
    source_role_artifact_id: uuid.UUID | None = None
    candidates: CreatorCandidatesPayload | None = None
    candidates_artifact_id: uuid.UUID | None = None
    scores: CreatorScoresPayload | None = None
    scores_artifact_id: uuid.UUID | None = None
    outreach_drafts: OutreachDraftsPayload | None = None
    outreach_drafts_artifact_id: uuid.UUID | None = None
