import uuid
from datetime import datetime
from typing import Literal

from sqlmodel import Field, SQLModel

from app.modules.campaign.enums import CampaignStatus
from app.modules.campaign_internationalization.models import (
    CampaignCountryGenerationStatus,
)
from app.modules.cultural_guardrails.schemas import (
    CalendarFitAssessment,
    CulturalRiskAssessment,
    GuardrailReviewDecision,
)


class CampaignInternationalizationCreate(SQLModel):
    source_campaign_id: uuid.UUID
    target_country_codes: list[str] = Field(min_length=1)


class CampaignInternationalizationPublic(SQLModel):
    id: uuid.UUID
    source_campaign_id: uuid.UUID
    name: str
    status: CampaignStatus
    target_country_codes: list[str]
    created_at: datetime
    updated_at: datetime


class CampaignShortGenerationPublic(SQLModel):
    id: uuid.UUID
    source_short_id: uuid.UUID
    country_code: str
    status: CampaignCountryGenerationStatus
    source_name: str
    source_date: datetime
    localized_name: str | None = None
    voiceover_text: str | None = None
    rationale: str | None = None
    video_asset_id: uuid.UUID | None = None
    error_message: str | None = None
    cultural_risk: CulturalRiskAssessment | None = None
    created_at: datetime
    updated_at: datetime


class CampaignCountryGenerationPublic(SQLModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    country_code: str
    status: CampaignCountryGenerationStatus
    target_language_name: str | None = None
    target_language_code: str | None = None
    headline: str | None = None
    body: str | None = None
    call_to_action: str | None = None
    rationale: str | None = None
    video_asset_id: uuid.UUID | None = None
    error_message: str | None = None
    guardrail_status: Literal["clear", "review_required", "blocked", "unknown"] = (
        "unknown"
    )
    guardrail_artifact_id: uuid.UUID | None = None
    guardrail_artifact_hash: str | None = None
    cultural_risk: CulturalRiskAssessment | None = None
    calendar_fit: CalendarFitAssessment | None = None
    guardrail_approvals: list[GuardrailReviewDecision] = Field(default_factory=list)
    shorts: list[CampaignShortGenerationPublic] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class GuardrailReviewRequest(SQLModel):
    artifact_id: uuid.UUID
    artifact_hash: str = Field(min_length=64, max_length=64)
    gate: Literal["cultural_guardrail", "calendar_guardrail"]
    decision: Literal["approved", "overridden", "rejected"]
    rationale: str | None = Field(default=None, max_length=2000)


class CampaignCountryGenerationsPublic(SQLModel):
    data: list[CampaignCountryGenerationPublic]
    count: int
