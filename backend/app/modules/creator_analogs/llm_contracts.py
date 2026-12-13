"""LLM output models: lenient (defaults, extra ignored), validated afterwards in code."""

from pydantic import BaseModel, ConfigDict, Field

# Category and rating stay plain strings here: an unexpected value must drop that
# one field/candidate in verification, not fail the whole model response.


class _Lenient(BaseModel):
    model_config = ConfigDict(extra="ignore")


class RoleEvidenceOut(_Lenient):
    material_id: str | None = None
    citation_id: str | None = None
    quote: str = ""
    supports: list[str] = Field(default_factory=list)


class SourceRoleProposalOut(_Lenient):
    creator_mentioned: bool = False
    creator_name: str | None = None
    category: str | None = None
    campaign_role: str | None = None
    public_role: str | None = None
    genre_or_topic: str | None = None
    audience: str | None = None
    style: str | None = None
    evidence: list[RoleEvidenceOut] = Field(default_factory=list)
    notes: str | None = None


class SignalOut(_Lenient):
    rating: str | None = None
    summary: str | None = None
    value: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)


class CandidateOut(_Lenient):
    name: str = ""
    category: str | None = None
    summary: str | None = None
    official_url: str | None = None
    profile_urls: list[str] = Field(default_factory=list)
    identity_evidence_ids: list[str] = Field(default_factory=list)
    role_topic: SignalOut = Field(default_factory=SignalOut)
    style: SignalOut = Field(default_factory=SignalOut)
    followers: SignalOut = Field(default_factory=SignalOut)
    local_popularity: SignalOut = Field(default_factory=SignalOut)
    brand_safety: SignalOut = Field(default_factory=SignalOut)


class CandidateExtractionOut(_Lenient):
    candidates: list[CandidateOut] = Field(default_factory=list, max_length=18)
    notes: str | None = None


class OutreachDraftOut(_Lenient):
    candidate_id: str = ""
    subject: str = ""
    body: str = ""
    personalization_evidence_ids: list[str] = Field(default_factory=list)


class OutreachDraftsOut(_Lenient):
    drafts: list[OutreachDraftOut] = Field(default_factory=list)
