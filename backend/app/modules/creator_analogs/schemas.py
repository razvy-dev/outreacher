"""Artifact payload models (CA01/CA02/CA03) that double as API models."""

import uuid
from datetime import datetime
from typing import Literal, get_args

from pydantic import BaseModel, Field

CreatorCategory = Literal["singer_musician", "youtuber", "other_public_figure"]
RoleStatus = Literal["proposed", "confirmed", "unknown", "no_creator"]
FieldProvenance = Literal["materials", "public_source", "user", "unknown"]
RoleField = Literal[
    "creator_name",
    "category",
    "campaign_role",
    "public_role",
    "genre_or_topic",
    "audience",
    "style",
]
SignalKey = Literal[
    "role_topic", "style", "followers", "local_popularity", "brand_safety"
]
Rating = Literal["positive", "mixed", "negative"]
CandidatesStatus = Literal["ok", "insufficient_evidence", "unavailable"]
StatusReason = Literal[
    "fewer_than_minimum_contactable",
    "no_public_evidence_found",
    "candidate_pages_not_accessible",
]
JobName = Literal["source_role", "discovery", "outreach_drafts"]
DraftOrigin = Literal["generated", "edited"]
ExclusionReason = Literal[
    "name_not_in_evidence",
    "no_evidence",
    "no_fit_evidence",
    "no_fetchable_own_page",
    "platform_page_not_publicly_readable",
    "own_page_not_confirmed",
    "robots_disallowed",
    "fetch_failed",
    "no_email_on_page",
    "email_obfuscated",
    "email_not_business_labeled",
    "verification_time_budget_exhausted",
    "over_candidate_cap",
]

CATEGORIES: tuple[CreatorCategory, ...] = get_args(CreatorCategory)
ROLE_FIELDS: tuple[RoleField, ...] = get_args(RoleField)
SIGNAL_KEYS: tuple[SignalKey, ...] = get_args(SignalKey)
RATINGS: tuple[Rating, ...] = get_args(Rating)
EXCLUSION_REASONS: tuple[ExclusionReason, ...] = get_args(ExclusionReason)


# ---------------------------------------------------------------- CA01 role


class MaterialRead(BaseModel):
    material_id: str
    kind: str
    label: str
    chars: int
    truncated: bool
    available: bool


class RoleEvidence(BaseModel):
    evidence_id: str
    kind: Literal["campaign_material", "web_citation"]
    material_id: str | None = None
    label: str
    quote: str = Field(max_length=900)
    url: str | None = None
    title: str | None = None
    source_record_id: uuid.UUID | None = None
    supports: list[RoleField] = Field(default_factory=list)


class SourceCreatorRolePayload(BaseModel):
    schema_version: Literal["ca01.v1"] = "ca01.v1"
    revision: int = Field(ge=1)
    status: RoleStatus
    creator_name: str | None = Field(default=None, max_length=200)
    category: CreatorCategory | None = None
    campaign_role: str | None = Field(default=None, max_length=500)
    public_role: str | None = Field(default=None, max_length=300)
    genre_or_topic: str | None = Field(default=None, max_length=300)
    audience: str | None = Field(default=None, max_length=300)
    style: str | None = Field(default=None, max_length=300)
    field_provenance: dict[str, FieldProvenance] = Field(default_factory=dict)
    evidence: list[RoleEvidence] = Field(default_factory=list)
    unknown_reason: str | None = None
    materials_read: list[MaterialRead] = Field(default_factory=list)
    access_limitations: list[str] = Field(default_factory=list)
    user_edited_fields: list[RoleField] = Field(default_factory=list)
    proposed_at: datetime | None = None
    confirmed_by_user_id: uuid.UUID | None = None
    confirmed_at: datetime | None = None
    confirmation_note: str | None = Field(default=None, max_length=2000)
    updated_at: datetime


# ---------------------------------------------------------- CA02 candidates


class EvidenceItem(BaseModel):
    evidence_id: str
    kind: Literal["search_citation", "fetched_page"]
    excerpt_origin: Literal["search_provider_summary", "page_text"]
    url: str
    title: str
    publisher: str
    excerpt: str = Field(max_length=900)
    source_record_id: uuid.UUID | None = None
    retrieved_at: datetime


class CreatorSignal(BaseModel):
    key: SignalKey
    status: Literal["evidenced", "unknown"]
    rating: Rating | None = None
    value: str | None = Field(default=None, max_length=120)
    summary: str | None = Field(default=None, max_length=500)
    evidence_ids: list[str] = Field(default_factory=list)
    unknown_reason: str | None = None


class ProfileLink(BaseModel):
    platform: str
    url: str
    handle: str | None = None


class BusinessContact(BaseModel):
    email: str
    source_url: str
    source_title: str
    source_excerpt: str = Field(max_length=300)
    source_relation: Literal["own_page", "linked_business_page"]
    linked_from_url: str | None = None
    business_label: str
    verification: Literal["verbatim_on_fetched_public_page"] = (
        "verbatim_on_fetched_public_page"
    )
    evidence_id: str
    retrieved_at: datetime
    other_emails_on_page: list[str] = Field(default_factory=list, max_length=2)


class CreatorCandidate(BaseModel):
    candidate_id: str
    name: str
    category: CreatorCategory
    summary: str | None = Field(default=None, max_length=500)
    official_url: str | None = None
    profile_urls: list[ProfileLink] = Field(default_factory=list)
    contact: BusinessContact
    signals: list[CreatorSignal]
    evidenced_signal_count: int
    identity_evidence_ids: list[str] = Field(default_factory=list)
    dismissed: bool = False
    linked_creator_id: uuid.UUID | None = None
    library_match: Literal["none", "existing", "created"] = "none"


class ExclusionCount(BaseModel):
    reason: ExclusionReason
    count: int


class SearchStats(BaseModel):
    provider: Literal["openai_web_search"] = "openai_web_search"
    adapter_version: str
    model: str
    calls_planned: int
    calls_succeeded: int
    calls_failed: int
    citations_kept: int
    citations_dropped: dict[str, int] = Field(default_factory=dict)
    pages_fetched: int
    pages_failed: int


class CreatorCandidatesPayload(BaseModel):
    schema_version: Literal["ca02.v1"] = "ca02.v1"
    revision: int = Field(ge=1)
    role_artifact_id: uuid.UUID
    target_country_code: str
    target_country_name: str
    status: CandidatesStatus
    status_reason: StatusReason | None = None
    status_message: str | None = None
    minimum_required: int = 1
    contactable_count: int
    candidates: list[CreatorCandidate] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    excluded: list[ExclusionCount] = Field(default_factory=list)
    search: SearchStats
    access_limitations: list[str] = Field(default_factory=list)
    analogy_disclaimer: str
    generated_at: datetime
    updated_at: datetime


# -------------------------------------------------------- CA03 outreach


class OutreachDraftVersion(BaseModel):
    version: int
    subject: str = Field(max_length=200)
    body: str = Field(max_length=3000)
    origin: DraftOrigin
    created_at: datetime
    created_by_user_id: uuid.UUID | None = None


class OutreachDraft(BaseModel):
    draft_id: str
    candidate_id: str
    candidate_name: str
    recipient_email: str
    email_source_url: str
    language_code: str | None = None
    status: Literal["draft", "approved", "rejected"] = "draft"
    current_version: int
    versions: list[OutreachDraftVersion] = Field(max_length=10)
    requested_deliverables: str | None = Field(default=None, max_length=1000)
    usage_rights_terms: str | None = Field(default=None, max_length=1000)
    terms_confirmed: Literal[False] = False
    personalization_evidence_ids: list[str] = Field(default_factory=list)
    candidates_artifact_id: uuid.UUID
    decided_by_user_id: uuid.UUID | None = None
    decided_at: datetime | None = None
    decision_note: str | None = Field(default=None, max_length=2000)


class OutreachDraftsPayload(BaseModel):
    schema_version: Literal["ca03.v1"] = "ca03.v1"
    revision: int = Field(ge=1)
    role_artifact_id: uuid.UUID
    candidates_artifact_id: uuid.UUID
    drafts: list[OutreachDraft] = Field(default_factory=list)
    send_capability_enabled: Literal[False] = False
    review_note: str
    warnings: list[str] = Field(default_factory=list)
    updated_at: datetime


# ------------------------------------------------------------ API envelope


class SourceRoleArtifact(BaseModel):
    artifact_id: uuid.UUID
    output_hash: str
    created_at: datetime
    payload: SourceCreatorRolePayload


class CandidatesArtifact(BaseModel):
    artifact_id: uuid.UUID
    output_hash: str
    created_at: datetime
    stale: bool
    payload: CreatorCandidatesPayload


class OutreachDraftsArtifact(BaseModel):
    artifact_id: uuid.UUID
    output_hash: str
    created_at: datetime
    stale: bool
    stale_draft_ids: list[str] = Field(default_factory=list)
    payload: OutreachDraftsPayload


class JobState(BaseModel):
    status: Literal["idle", "running", "succeeded", "failed"]
    attempt_id: uuid.UUID | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None


class CreatorAnalogsJobs(BaseModel):
    source_role: JobState
    discovery: JobState
    outreach_drafts: JobState


class CreatorAnalogsGates(BaseModel):
    discovery_allowed: bool
    discovery_blocked_code: str | None = None
    drafts_allowed: bool
    drafts_blocked_code: str | None = None
    discovery_attempts_used: int
    discovery_attempts_max: int


class CreatorAnalogsOverview(BaseModel):
    run_id: uuid.UUID
    campaign_id: uuid.UUID
    target_country_code: str
    target_country_name: str
    source_country_name: str
    target_language_code: str | None = None
    source_role: SourceRoleArtifact | None = None
    candidates: CandidatesArtifact | None = None
    outreach_drafts: OutreachDraftsArtifact | None = None
    jobs: CreatorAnalogsJobs
    gates: CreatorAnalogsGates
    category_labels: dict[str, str]
    analogy_disclaimer: str
    review_note: str


class CreatorAnalogsJobAccepted(BaseModel):
    job: JobName
    attempt_id: uuid.UUID
    status: Literal["running"] = "running"


# ----------------------------------------------------------- request bodies


class SourceRoleDecision(BaseModel):
    expected_artifact_id: uuid.UUID | None = None
    decision: Literal["confirm", "no_creator"]
    creator_name: str | None = Field(default=None, min_length=1, max_length=200)
    category: CreatorCategory | None = None
    campaign_role: str | None = Field(default=None, max_length=500)
    public_role: str | None = Field(default=None, max_length=300)
    genre_or_topic: str | None = Field(default=None, max_length=300)
    audience: str | None = Field(default=None, max_length=300)
    style: str | None = Field(default=None, max_length=300)
    note: str | None = Field(default=None, max_length=2000)


class CandidateUpdate(BaseModel):
    expected_artifact_id: uuid.UUID
    dismissed: bool


class CandidateLibraryLink(BaseModel):
    expected_artifact_id: uuid.UUID


class OutreachDraftsGenerate(BaseModel):
    expected_candidates_artifact_id: uuid.UUID
    candidate_ids: list[str] = Field(min_length=1, max_length=6)
    requested_deliverables: str | None = Field(default=None, max_length=1000)
    usage_rights_terms: str | None = Field(default=None, max_length=1000)
    regenerate: bool = False


class OutreachDraftUpdate(BaseModel):
    expected_artifact_id: uuid.UUID
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=3000)


class OutreachDraftDecision(BaseModel):
    expected_artifact_id: uuid.UUID
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=2000)
