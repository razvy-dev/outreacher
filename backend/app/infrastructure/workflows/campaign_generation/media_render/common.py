"""Shared persistence, asset and input helpers for the N19-N24 media nodes."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlmodel import col, select

from app.core.exceptions import AppError
from app.infrastructure.storage import build_storage_key
from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
    NormalizedBox,
    canonical_hash,
)
from app.infrastructure.workflows.campaign_generation.media_render.compiler import (
    MediaCompileError,
)
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowAttempt,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
    ensure_local_source,
    focus_short,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.assets.enums import AssetKind, AssetProcessingStatus
from app.modules.assets.models import Asset

logger = logging.getLogger(__name__)

MEDIA_RENDER_SERVICE_VERSION = "campaign-media-render-v2"
SCHEMA_VERSION = "1.0"

GraphNode = Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]


class NodeUnavailable(Exception):
    """Expected capability gap: persisted as an explicit ``unavailable`` artifact."""

    def __init__(self, reason: str, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.extra = extra


@dataclass
class NodeResult:
    payload: dict[str, Any]
    assets: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    provider: str | None = None
    model_version: str | None = None


def _safe_failure(exc: Exception) -> tuple[str, str]:
    if isinstance(exc, MediaCompileError):
        return exc.code, exc.message[:500]
    if isinstance(exc, AppError):
        return exc.code, exc.message[:500]
    return "node_execution_failed", f"{type(exc).__name__} during media node execution."


async def run_media_node(
    *,
    deps: CampaignGraphDeps,
    state: CampaignGenerationState,
    node_id: str,
    input_node_ids: tuple[str, ...],
    body: Callable[[], Awaitable[NodeResult]],
) -> dict[str, Any]:
    """Attempt -> artifact bookkeeping shared by every media node.

    - success: ``save_artifact`` with the node payload (and asset refs);
    - ``NodeUnavailable``: same attempt saves ``{"status": "unavailable", ...}``;
    - any other error: ``fail_attempt`` keeps the failure, then a new attempt
      persists an ``unavailable`` artifact pointing at the failed attempt.
    """
    outputs = state.get("node_outputs", {})
    artifact_ids = state.get("workflow_artifact_ids", {})
    input_hash = canonical_hash(
        {
            "node_id": node_id,
            "service_version": MEDIA_RENDER_SERVICE_VERSION,
            "inputs": {key: outputs.get(key) for key in input_node_ids},
            "focus_short_id": str(getattr(focus_short(state), "source_short_id", "")),
        }
    )
    input_artifacts = [
        artifact_ids[key] for key in input_node_ids if key in artifact_ids
    ]
    attempt = deps.persistence.begin_attempt(
        run=deps.run,
        node_id=node_id,
        input_hash=input_hash,
        input_artifact_ids=input_artifacts,
        service_version=MEDIA_RENDER_SERVICE_VERSION,
    )
    try:
        try:
            result = await body()
        except NodeUnavailable as gap:
            result = NodeResult(
                payload={
                    "status": "unavailable",
                    "reason": gap.reason,
                    "message": gap.message[:1000],
                    **gap.extra,
                },
                warnings=[f"{node_id} unavailable: {gap.reason}"],
            )
        artifact = deps.persistence.save_artifact(
            run=deps.run,
            attempt=attempt,
            payload=result.payload,
            schema_version=SCHEMA_VERSION,
            assets=result.assets or None,
            warnings=result.warnings[:100],
            provider=result.provider,
            model_version=result.model_version,
        )
        return {
            "workflow_artifact_ids": {node_id: artifact.id},
            "node_outputs": {node_id: result.payload},
        }
    except Exception as exc:
        code, message = _safe_failure(exc)
        logger.warning("media node %s failed code=%s", node_id, code)
        deps.persistence.fail_attempt(attempt, code=code, message=message)
        return _persist_failure_artifact(
            deps=deps,
            node_id=node_id,
            input_hash=input_hash,
            input_artifacts=input_artifacts,
            failed_attempt=attempt,
            code=code,
            message=message,
        )


def _persist_failure_artifact(
    *,
    deps: CampaignGraphDeps,
    node_id: str,
    input_hash: str,
    input_artifacts: list[UUID],
    failed_attempt: CampaignWorkflowAttempt,
    code: str,
    message: str,
) -> dict[str, Any]:
    payload = {
        "status": "unavailable",
        "reason": code,
        "message": message,
        "failed_attempt_id": str(failed_attempt.id),
    }
    attempt = deps.persistence.begin_attempt(
        run=deps.run,
        node_id=node_id,
        input_hash=input_hash,
        input_artifact_ids=input_artifacts,
        service_version=MEDIA_RENDER_SERVICE_VERSION,
    )
    artifact = deps.persistence.save_artifact(
        run=deps.run,
        attempt=attempt,
        payload=payload,
        schema_version=SCHEMA_VERSION,
        warnings=[f"{node_id} failed: {code}"],
    )
    return {
        "workflow_artifact_ids": {node_id: artifact.id},
        "node_outputs": {node_id: payload},
    }


def read_edit_decision_list(state: CampaignGenerationState) -> EditDecisionList:
    payload = state.get("node_outputs", {}).get("N15")
    if not payload or payload.get("status") == "unavailable":
        raise NodeUnavailable(
            "edit_plan_missing", "No persisted N15 edit decision list is available."
        )
    try:
        return EditDecisionList.model_validate(
            payload.get("edit_decision_list", payload)
        )
    except ValueError as exc:
        raise NodeUnavailable(
            "edit_plan_invalid",
            "N15 payload does not match the shared EditDecisionList schema.",
        ) from exc


def placement_safe_zone(state: CampaignGenerationState) -> NormalizedBox | None:
    """First N11 constraint safe zone, when the placement rules provide one."""
    placement = state.get("node_outputs", {}).get("N11") or {}
    for constraint in placement.get("constraints") or []:
        if isinstance(constraint, dict) and constraint.get("safe_zone"):
            try:
                return NormalizedBox.model_validate(constraint["safe_zone"])
            except ValueError:
                continue
    return None


@dataclass(frozen=True)
class FocusSource:
    asset_id: UUID
    local_path: Path


async def resolve_focus_source(
    deps: CampaignGraphDeps, state: CampaignGenerationState, edl: EditDecisionList
) -> FocusSource:
    """The focus Short's org-owned source asset; every scene must reference it."""
    short = focus_short(state)
    generation_input = state.get("generation_input")
    if short is None or generation_input is None:
        raise NodeUnavailable("no_focus_short", "This run has no source Short.")
    asset = deps.session.exec(
        select(Asset).where(
            col(Asset.storage_key) == short.storage_key,
            col(Asset.organization_id) == generation_input.organization_id,
        )
    ).first()
    if asset is None or asset.kind != AssetKind.VIDEO:
        raise NodeUnavailable(
            "focus_source_asset_missing",
            "The focus Short's source video asset is missing or not a video.",
        )
    foreign = sorted(
        {str(s.source_asset_id) for s in edl.scenes if s.source_asset_id != asset.id}
    )
    if foreign:
        raise NodeUnavailable(
            "edl_source_not_focus_short",
            "Every EDL scene must cut from the focus Short's source asset; "
            "multi-source compositions are not supported.",
            foreign_asset_ids=foreign[:20],
            expected_asset_id=str(asset.id),
        )
    asset_id = asset.id
    # End the read transaction before long S3/FFmpeg work (no idle-in-transaction).
    deps.session.commit()
    return FocusSource(
        asset_id=asset_id, local_path=await ensure_local_source(deps, short)
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


async def store_private_asset(
    *,
    deps: CampaignGraphDeps,
    organization_id: UUID,
    data: bytes,
    mime: str,
    kind: AssetKind,
    origin: str,
    filename: str,
    duration_ms: int | None = None,
    width: int | None = None,
    height: int | None = None,
) -> Asset:
    """Upload bytes under the org asset prefix and create a READY Asset row."""
    key = build_storage_key(
        prefix=f"organizations/{organization_id}/assets",
        filename=filename,
        content_type=mime,
    )
    await deps.storage.upload(key=key, data=data, content_type=mime)
    asset = Asset(
        organization_id=organization_id,
        storage_key=key,
        checksum=hashlib.sha256(data).hexdigest(),
        mime=mime,
        size=len(data),
        duration=round(duration_ms / 1000) if duration_ms else None,
        width=width,
        height=height,
        kind=kind,
        origin=origin[:2048],
        processing_status=AssetProcessingStatus.READY,
    )
    try:
        deps.session.add(asset)
        deps.session.commit()
        deps.session.refresh(asset)
    except Exception:
        deps.session.rollback()
        await deps.storage.delete(key=key)
        raise
    return asset


async def read_file_bytes(path: Path) -> bytes:
    return await asyncio.to_thread(path.read_bytes)


async def download_owned_asset(
    deps: CampaignGraphDeps, *, asset_id: UUID, organization_id: UUID, suffix: str
) -> Path:
    asset = deps.session.exec(
        select(Asset).where(
            col(Asset.id) == asset_id, col(Asset.organization_id) == organization_id
        )
    ).first()
    if asset is None:
        raise NodeUnavailable(
            "asset_not_found", "A referenced media asset is missing for this org."
        )
    asset_id, storage_key, checksum = asset.id, asset.storage_key, asset.checksum
    deps.session.commit()
    path = deps.work_dir / f"asset-{asset_id}{suffix}"
    if not path.exists():
        data = await deps.storage.download_bytes(key=storage_key)
        if hashlib.sha256(data).hexdigest() != checksum:
            raise NodeUnavailable(
                "asset_checksum_mismatch", "Stored asset bytes fail checksum."
            )
        deps.work_dir.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_bytes, data)
    return path
