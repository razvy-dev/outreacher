"""Typed results and service boundary for deterministic video validation nodes."""

from __future__ import annotations

from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)


class ValidationCheck(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str = Field(min_length=1, max_length=64)
    status: Literal["passed", "failed", "unknown", "warning"]
    message: str = Field(min_length=1, max_length=500)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


class RenderPreflightResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["ready", "blocked", "unavailable"]
    checks: list[ValidationCheck] = Field(default_factory=list, max_length=100)
    blockers: list[str] = Field(default_factory=list, max_length=50)
    warnings: list[str] = Field(default_factory=list, max_length=50)
    selected_placement: str | None = Field(default=None, max_length=64)
    source_asset_ids: list[UUID] = Field(default_factory=list, max_length=20)
    planned_operations: list[str] = Field(default_factory=list, max_length=100)


class TechnicalRenderQAResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["passed", "failed", "unavailable"]
    video_asset_id: UUID | None = None
    video_checksum: str | None = Field(default=None, min_length=1, max_length=128)
    full_decode_passed: bool | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)
    audio_video_drift_ms: int | None = Field(default=None, ge=0)
    black_frame_detected: bool | None = None
    frozen_frame_detected: bool | None = None
    checks: list[ValidationCheck] = Field(default_factory=list, max_length=200)
    critical_issues: list[str] = Field(default_factory=list, max_length=100)
    warnings: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def require_media_metadata_when_available(self) -> TechnicalRenderQAResult:
        if self.status != "unavailable" and any(
            value is None
            for value in (
                self.video_asset_id,
                self.video_checksum,
                self.full_decode_passed,
                self.duration_ms,
                self.width,
                self.height,
            )
        ):
            raise ValueError("available technical QA results require media metadata")
        if self.status == "passed" and self.full_decode_passed is not True:
            raise ValueError("passed technical QA requires a successful full decode")
        return self


class CampaignMediaValidationServices(Protocol):
    """Deterministic bounded media validation; implementations own ffprobe/FFmpeg."""

    async def preflight_render(
        self, state: CampaignGenerationState
    ) -> RenderPreflightResult: ...

    async def validate_render_technically(
        self, state: CampaignGenerationState
    ) -> TechnicalRenderQAResult: ...
