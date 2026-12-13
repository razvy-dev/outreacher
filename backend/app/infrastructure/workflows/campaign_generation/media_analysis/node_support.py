"""Shared persistence/asset helpers for the media-analysis graph nodes."""

from __future__ import annotations

import hashlib
import logging
import uuid
from pathlib import Path
from typing import Any

from sqlmodel import col, select

from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowAttempt,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
)
from app.modules.assets.models import Asset

logger = logging.getLogger(__name__)

SCHEMA_VERSION = "1"


def find_asset_by_storage_key(
    deps: CampaignGraphDeps, storage_key: str
) -> Asset | None:
    return deps.session.exec(
        select(Asset).where(
            col(Asset.storage_key) == storage_key,
            col(Asset.organization_id) == deps.run.organization_id,
        )
    ).first()


def find_asset_by_id(deps: CampaignGraphDeps, asset_id: Any) -> Asset | None:
    try:
        parsed = uuid.UUID(str(asset_id))
    except (TypeError, ValueError):
        return None
    return deps.session.exec(
        select(Asset).where(
            col(Asset.id) == parsed,
            col(Asset.organization_id) == deps.run.organization_id,
        )
    ).first()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def upstream_artifact_ids(state: Any, *node_ids: str) -> list[uuid.UUID]:
    ids = state.get("workflow_artifact_ids") or {}
    out: list[uuid.UUID] = []
    for node_id in node_ids:
        value = ids.get(node_id)
        if value is None:
            continue
        try:
            out.append(uuid.UUID(str(value)))
        except ValueError:
            continue
    return out


def save_success(
    deps: CampaignGraphDeps,
    attempt: CampaignWorkflowAttempt,
    node_id: str,
    payload: dict[str, Any],
    *,
    warnings: list[str] | None = None,
    provider: str | None = None,
    model_version: str | None = None,
    prompt_id: str | None = None,
    prompt_hash: str | None = None,
    usage: dict[str, Any] | None = None,
    evidence: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    artifact = deps.persistence.save_artifact(
        run=deps.run,
        attempt=attempt,
        payload=payload,
        schema_version=SCHEMA_VERSION,
        evidence=evidence,
        warnings=warnings,
        provider=provider,
        model_version=model_version,
        prompt_id=prompt_id,
        prompt_hash=prompt_hash,
        usage=usage,
    )
    return {
        "workflow_artifact_ids": {node_id: artifact.id},
        "node_outputs": {node_id: payload},
    }


def save_unavailable(
    deps: CampaignGraphDeps,
    attempt: CampaignWorkflowAttempt,
    node_id: str,
    reason: str,
    **extra: Any,
) -> dict[str, Any]:
    """Persist an explicit ``unavailable`` artifact (non-failure: capability absent)."""
    payload: dict[str, Any] = {"status": "unavailable", "reason": reason, **extra}
    return save_success(deps, attempt, node_id, payload, warnings=[reason])


def save_failure(
    deps: CampaignGraphDeps,
    attempt: CampaignWorkflowAttempt,
    node_id: str,
    *,
    code: str,
    message: str,
    **extra: Any,
) -> dict[str, Any]:
    """Persist an ``unavailable`` artifact, then mark the attempt failed.

    Order matters: ``save_artifact`` marks the attempt succeeded, so
    ``fail_attempt`` runs last and keeps ``output_artifact_ids``.
    """
    try:
        deps.session.rollback()
        update = save_unavailable(deps, attempt, node_id, code, **extra)
        deps.persistence.fail_attempt(attempt, code=code, message=message)
    except Exception:  # noqa: BLE001 - persistence itself is broken
        logger.exception("media_node_failure_persist_failed node=%s", node_id)
        return {"stage_errors": {node_id: code}}
    return update
