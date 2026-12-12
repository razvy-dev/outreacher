"""Versioned workflow artifact contracts shared by campaign node services."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AssetReference(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    checksum: str = Field(min_length=1, max_length=128)
    mime: str = Field(min_length=1, max_length=255)


class EvidenceReference(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["source", "knowledge_passage", "interest_role", "placement_rule"]
    reference_id: str = Field(min_length=1, max_length=128)
    content_hash: str | None = Field(default=None, max_length=128)


class ClaimReference(BaseModel):
    """Claim provenance carried with creative artifacts; never implicit approval."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_id: str = Field(min_length=1, max_length=128)
    statement_hash: str = Field(min_length=64, max_length=64)
    status: Literal["approved", "verified", "hypothesis", "unknown"]
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)


class ArtifactEnvelope(BaseModel):
    """Validated result metadata; payload is stored as a versioned artifact."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    artifact_id: UUID
    campaign_id: UUID
    generation_id: UUID
    organization_id: UUID
    country_code: str = Field(min_length=2, max_length=2)
    node_id: str = Field(min_length=3, max_length=64)
    schema_version: str = Field(min_length=1, max_length=32)
    input_hash: str = Field(min_length=64, max_length=64)
    output_hash: str = Field(min_length=64, max_length=64)
    payload: dict[str, Any]
    claims: list[ClaimReference] = Field(default_factory=list)
    assets: list[AssetReference] = Field(default_factory=list)
    evidence: list[EvidenceReference] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime


class NodeError(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=500)
    retryable: bool = False


def canonical_hash(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()
