"""Shared helpers to read stored artifacts and enforce the confirm-before-search gate."""

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ValidationError

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowArtifact,
    CampaignWorkflowRun,
)
from app.modules.creator_analogs.constants import NODE_SOURCE_ROLE
from app.modules.creator_analogs.repository import CreatorAnalogsRepository
from app.modules.creator_analogs.schemas import SourceCreatorRolePayload


def now_utc() -> datetime:
    return datetime.now(UTC)


def parse_artifact[T: BaseModel](
    artifact: CampaignWorkflowArtifact | None, model: type[T]
) -> T | None:
    """Validate a stored payload; a payload that no longer validates reads as absent."""
    if artifact is None:
        return None
    try:
        return model.model_validate(artifact.payload)
    except ValidationError:
        return None


def raw_payload(artifact: CampaignWorkflowArtifact | None) -> dict[str, Any] | None:
    return dict(artifact.payload) if artifact is not None and artifact.payload else None


def require_confirmed_role(
    repository: CreatorAnalogsRepository, run: CampaignWorkflowRun
) -> tuple[CampaignWorkflowArtifact, SourceCreatorRolePayload]:
    """Latest CA01 must be confirmed and carry a matching approval row."""
    artifact = repository.latest(run.id, NODE_SOURCE_ROLE)
    payload = parse_artifact(artifact, SourceCreatorRolePayload)
    if artifact is None or payload is None:
        raise AppError(
            409,
            "source_creator_role_not_confirmed",
            "Confirm or correct the source creator role before searching for analogs.",
        )
    if payload.status == "no_creator":
        raise AppError(
            409,
            "source_creator_not_present",
            "The source campaign was marked as having no creator to match.",
        )
    if (
        payload.status != "confirmed"
        or repository.role_approval(run.id, artifact) is None
    ):
        raise AppError(
            409,
            "source_creator_role_not_confirmed",
            "Confirm or correct the source creator role before searching for analogs.",
        )
    return artifact, payload


def previous_revision(artifact: CampaignWorkflowArtifact | None) -> int:
    value = artifact.payload.get("revision") if artifact is not None else 0
    return int(value) if isinstance(value, int) else 0
