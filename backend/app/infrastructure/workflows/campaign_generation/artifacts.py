"""Versioned workflow artifact contracts shared by campaign node services."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AssetReference(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    checksum: str = Field(min_length=1, max_length=128)
    mime: str = Field(min_length=1, max_length=255)


class AssetRightsAttestation(BaseModel):
    """User supplied authority for a particular immutable asset version."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    asset_checksum: str = Field(min_length=1, max_length=128)
    basis: Literal["owned", "licensed", "authorized"]
    attested_by_user_id: UUID
    attested_at: datetime


class NormalizedBox(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)

    @model_validator(mode="after")
    def stays_within_canvas(self) -> NormalizedBox:
        if self.x + self.width > 1.0 or self.y + self.height > 1.0:
            raise ValueError("overlay box extends beyond the normalized canvas")
        return self


class EvidenceReference(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal[
        "source",
        "knowledge_passage",
        "interest_role",
        "placement_rule",
        "product_record",
    ]
    reference_id: str = Field(min_length=1, max_length=128)
    content_hash: str | None = Field(default=None, max_length=128)


class ClaimReference(BaseModel):
    """Claim provenance carried with creative artifacts; never implicit approval."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_id: str = Field(min_length=1, max_length=128)
    statement_hash: str = Field(min_length=64, max_length=64)
    status: Literal["approved", "verified", "hypothesis", "unknown"]
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)


class TextReplacement(BaseModel):
    """Localize one burned-in source text region in place (minimal-change edit).

    The renderer paints an opaque cover over ``box`` for the scene-relative
    window ``[start_ms, end_ms)`` and writes ``text`` inside it, fitted to the
    box. ``source_text`` is the OCR text being replaced (provenance only).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str = Field(min_length=1, max_length=500)
    source_text: str = Field(default="", max_length=500)
    box: NormalizedBox
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    reason: Literal[
        "source_language_message", "price_currency", "url", "phone", "legal", "cta"
    ]
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def valid_window(self) -> TextReplacement:
        if self.end_ms <= self.start_ms:
            raise ValueError("text replacement end_ms must be after start_ms")
        return self


class EditScene(BaseModel):
    """Declarative source/time operations; this contract never carries commands."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_asset_id: UUID
    source_in_ms: int = Field(ge=0)
    source_out_ms: int = Field(gt=0)
    output_start_ms: int = Field(ge=0)
    operation: Literal[
        "keep", "trim", "reorder", "overlay", "caption", "mask", "crop", "end_card"
    ]
    overlay_text: str | None = Field(default=None, max_length=2000)
    overlay_box: NormalizedBox | None = None
    audio_action: Literal[
        "keep", "mute", "replace_voiceover", "mix_approved", "unknown"
    ] = "unknown"
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)
    rationale: str = Field(min_length=1, max_length=2000)
    # Schema "1" extension (optional, backwards compatible): in-place
    # localization of several text regions within one kept scene.
    text_replacements: list[TextReplacement] = Field(
        default_factory=list, max_length=20
    )

    @model_validator(mode="after")
    def valid_source_range(self) -> EditScene:
        if self.source_out_ms <= self.source_in_ms:
            raise ValueError("source_out_ms must be greater than source_in_ms")
        return self


class EditDecisionList(BaseModel):
    """Versioned, declarative edit plan passed from N15 to render validation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = Field(default="1", max_length=32)
    strategy_id: UUID
    placement_rule_version: str | None = Field(default=None, max_length=64)
    scenes: list[EditScene] = Field(min_length=1, max_length=100)
    end_card_asset_id: UUID | None = None
    approved_cta: str | None = Field(default=None, max_length=1000)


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
