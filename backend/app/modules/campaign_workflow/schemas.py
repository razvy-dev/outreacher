"""API contracts for campaign workflow runs and human approval gates."""

import uuid
from datetime import datetime
from typing import Any, Literal

from sqlmodel import Field, SQLModel

from app.infrastructure.workflows.campaign_generation.models import (
    AttemptStatus,
    WorkflowStatus,
)

WorkflowGate = Literal["strategy", "final_output"]
ApprovalDecision = Literal["approved", "rejected"]


class WorkflowSafeError(SQLModel):
    code: str
    message: str


class WorkflowPendingGatePublic(SQLModel):
    """A gate whose current artifact version has no approval for its exact hash."""

    gate: WorkflowGate
    node_id: str
    artifact_id: uuid.UUID
    artifact_hash: str
    latest_decision: ApprovalDecision | None = None


class CampaignWorkflowRunSummary(SQLModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    generation_id: uuid.UUID
    country_code: str
    status: WorkflowStatus
    config_version: str
    pending_gates: list[WorkflowPendingGatePublic]
    started_at: datetime
    finished_at: datetime | None
    created_at: datetime


class CampaignWorkflowRunsPublic(SQLModel):
    data: list[CampaignWorkflowRunSummary]
    count: int


class CampaignWorkflowAttemptPublic(SQLModel):
    id: uuid.UUID
    node_id: str
    attempt: int
    status: AttemptStatus
    input_hash: str
    output_hash: str | None
    input_artifact_ids: list[str]
    output_artifact_ids: list[str]
    provider: str | None
    model_version: str | None
    service_version: str | None
    prompt_id: str | None
    prompt_hash: str | None
    usage: dict[str, Any]
    error: WorkflowSafeError | None
    started_at: datetime
    finished_at: datetime | None
    elapsed_ms: int | None


class CampaignWorkflowArtifactPublic(SQLModel):
    id: uuid.UUID
    node_id: str
    schema_version: str
    input_hash: str
    output_hash: str
    payload: dict[str, Any]
    asset_refs: list[dict[str, Any]]
    claims_refs: list[dict[str, Any]]
    evidence_refs: list[dict[str, Any]]
    warnings: list[str]
    created_at: datetime


class CampaignWorkflowApprovalPublic(SQLModel):
    id: uuid.UUID
    run_id: uuid.UUID
    gate: str
    decision: str
    artifact_id: uuid.UUID
    artifact_hash: str
    decided_by_user_id: uuid.UUID
    rationale: str | None
    created_at: datetime


class CampaignWorkflowRunDetail(CampaignWorkflowRunSummary):
    attempts: list[CampaignWorkflowAttemptPublic]
    artifacts: list[CampaignWorkflowArtifactPublic]
    approvals: list[CampaignWorkflowApprovalPublic]


class CampaignWorkflowApprovalCreate(SQLModel):
    artifact_id: uuid.UUID
    artifact_hash: str = Field(min_length=64, max_length=64)
    gate: WorkflowGate
    decision: ApprovalDecision
    rationale: str | None = Field(default=None, max_length=2000)
