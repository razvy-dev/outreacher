import uuid
from typing import Literal

from pydantic import BaseModel, Field


class EmbeddingsRefreshResult(BaseModel):
    refreshed: int
    skipped: int
    model: str
    dimensions: int


class InterestMatchRequest(BaseModel):
    source_entity_id: uuid.UUID
    source_country_code: str = Field(min_length=2, max_length=2)
    target_country_code: str = Field(min_length=2, max_length=2)
    limit: int = Field(default=5, ge=1, le=10)


class InterestMatchSource(BaseModel):
    entity_id: uuid.UUID
    canonical_name: str
    country_code: str
    role_id: uuid.UUID


class InterestMatchCandidate(BaseModel):
    entity_id: uuid.UUID
    canonical_name: str
    role_id: uuid.UUID
    country_code: str
    same_entity: bool
    match_kind: Literal["same_entity", "analog"]
    exact_alias: str | None
    role_similarity: float
    score: float
    selected: bool
    missing_components: list[Literal["audience", "seasonality"]]
    evidence_ids: list[str]
    reason: str


class InterestMatchResult(BaseModel):
    source: InterestMatchSource
    target_country_code: str
    scoring_version: str
    embedding_model: str
    score_mode: Literal["qualitative"]
    threshold: float
    no_match: bool
    missing_components: list[Literal["audience", "seasonality"]]
    applied_weights: dict[str, float]
    candidates: list[InterestMatchCandidate]
