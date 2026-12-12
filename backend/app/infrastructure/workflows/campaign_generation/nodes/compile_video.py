"""N21: compile an approved declarative edit plan via a controlled media port."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.workflows.campaign_generation.nodes.align_audio_and_captions import (
    AudioAlignmentResult,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_video_edit import (
    ValidatedVideoEditPlan,
)


class ResolvedMediaInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    local_path: Path
    checksum: str = Field(min_length=64, max_length=64)
    content_type: str = Field(min_length=1, max_length=128)


class MediaInputResolver(Protocol):
    async def resolve_owned_asset(
        self, asset_id: UUID, organization_id: UUID
    ) -> ResolvedMediaInput: ...


class CompiledVideoMetadata(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    duration_ms: int = Field(gt=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    video_codec: str = Field(min_length=1, max_length=64)
    audio_codec: str | None = Field(default=None, max_length=64)
    has_audio: bool


class VideoCompilerService(Protocol):
    async def compile_plan(
        self,
        *,
        scenes: list[dict[str, object]],
        output_path: Path,
        audio_asset: ResolvedMediaInput | None,
        captions: list[dict[str, object]],
        timeout_s: float,
    ) -> CompiledVideoMetadata: ...


class RenderAssetWriter(Protocol):
    async def save_rendered_video(
        self,
        *,
        path: Path,
        organization_id: UUID,
        campaign_id: UUID,
        generation_id: UUID,
        source_asset_ids: list[UUID],
        checksum: str,
        metadata: CompiledVideoMetadata,
    ) -> UUID: ...


class VideoCompileRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: UUID
    campaign_id: UUID
    generation_id: UUID
    output_directory: Path
    timeout_s: float = Field(default=600.0, gt=0, le=1800)
    max_output_bytes: int = Field(default=500 * 1024 * 1024, gt=0)


class VideoCompileResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: str
    video_asset_id: UUID
    checksum: str = Field(min_length=64, max_length=64)
    metadata: CompiledVideoMetadata
    source_asset_ids: list[UUID] = Field(min_length=1, max_length=120)
    warnings: list[str] = Field(default_factory=list, max_length=100)


async def compile_video(
    request: VideoCompileRequest,
    *,
    plan: ValidatedVideoEditPlan,
    alignment: AudioAlignmentResult,
    resolver: MediaInputResolver,
    compiler: VideoCompilerService,
    asset_writer: RenderAssetWriter,
) -> VideoCompileResult:
    """Resolve organization-owned assets and compile only validated plan data.

    The compiler port must use pinned FFmpeg, subprocess argument arrays (never
    shell strings), controlled per-job directories, format and resource limits.
    This adapter rejects blocked preflight inputs and only publishes the output
    after the media service returns validated metadata.
    """
    if plan.status != "valid":
        raise ValueError("Only a valid video edit plan can be rendered.")
    if alignment.status != "ready":
        raise ValueError("Only completed audio/caption alignment can be rendered.")

    request.output_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    scene_assets: dict[UUID, ResolvedMediaInput] = {}
    for scene in plan.plan.scenes:
        if scene.source_asset_id not in scene_assets:
            scene_assets[scene.source_asset_id] = await resolver.resolve_owned_asset(
                scene.source_asset_id,
                request.organization_id,
            )
    audio_asset = (
        await resolver.resolve_owned_asset(
            alignment.voiceover_asset_id,
            request.organization_id,
        )
        if alignment.voiceover_asset_id is not None
        else None
    )
    if audio_asset is None and any(
        scene.audio_action in {"replace_voiceover", "mix_approved"}
        for scene in plan.plan.scenes
    ):
        raise ValueError("The edit plan requires an approved voiceover asset.")

    output_path = request.output_directory / f"{request.generation_id}.mp4"
    scene_payload = [
        {
            **scene.model_dump(mode="json"),
            "source_path": str(scene_assets[scene.source_asset_id].local_path),
        }
        for scene in plan.plan.scenes
    ]
    metadata = await compiler.compile_plan(
        scenes=scene_payload,
        output_path=output_path,
        audio_asset=audio_asset,
        captions=[cue.model_dump(mode="json") for cue in alignment.captions],
        timeout_s=request.timeout_s,
    )
    if not output_path.is_file() or output_path.stat().st_size <= 0:
        raise RuntimeError("Video compiler did not produce an output file.")
    if metadata.duration_ms != plan.plan.output_duration_ms:
        output_path.unlink(missing_ok=True)
        raise ValueError(
            "Rendered video duration does not match the approved edit plan."
        )
    if not metadata.video_codec:
        output_path.unlink(missing_ok=True)
        raise ValueError("Rendered video metadata is missing its video codec.")
    if output_path.stat().st_size > request.max_output_bytes:
        output_path.unlink(missing_ok=True)
        raise ValueError("Rendered video exceeds the configured output size limit.")

    digest = hashlib.sha256()
    with output_path.open("rb") as video_file:
        for chunk in iter(lambda: video_file.read(1024 * 1024), b""):
            digest.update(chunk)
    checksum = digest.hexdigest()
    source_asset_ids = list(scene_assets)
    asset_id = await asset_writer.save_rendered_video(
        path=output_path,
        organization_id=request.organization_id,
        campaign_id=request.campaign_id,
        generation_id=request.generation_id,
        source_asset_ids=source_asset_ids,
        checksum=checksum,
        metadata=metadata,
    )
    return VideoCompileResult(
        status="rendered",
        video_asset_id=asset_id,
        checksum=checksum,
        metadata=metadata,
        source_asset_ids=source_asset_ids,
        warnings=[*plan.plan.warnings, *alignment.warnings],
    )
