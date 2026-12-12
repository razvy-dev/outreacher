"""Durable audit records for campaign-generation runs and node attempts."""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Column, Enum, UniqueConstraint
from sqlmodel import Field, SQLModel


def now_utc() -> datetime:
    return datetime.now(UTC)


class WorkflowStatus(StrEnum):
    RUNNING = "running"
    PAUSED = "paused"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AttemptStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


def enum_col(enum_type: type[StrEnum], name: str) -> Column[Any]:
    return Column(
        Enum(
            enum_type,
            name=name,
            native_enum=False,
            values_callable=lambda members: [item.value for item in members],
        ),
        nullable=False,
    )


class CampaignWorkflowRun(SQLModel, table=True):
    __tablename__ = "campaign_workflow_run"
    __table_args__ = (
        UniqueConstraint("generation_id", "input_hash", name="uq_campaign_run_input"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    campaign_id: uuid.UUID = Field(foreign_key="campaign.id", index=True)
    generation_id: uuid.UUID = Field(
        foreign_key="campaign_country_generation.id", index=True
    )
    country_code: str = Field(foreign_key="country.alpha2_code", max_length=2)
    input_hash: str = Field(max_length=64, index=True)
    snapshot: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    budget: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False, default=dict)
    )
    cancel_requested: bool = Field(default=False)
    config_version: str = Field(default="campaign-generation-v1", max_length=64)
    status: WorkflowStatus = Field(sa_column=enum_col(WorkflowStatus, "workflow_status"))
    attempt: int = Field(default=1, ge=1)
    lease_owner: str | None = Field(default=None, max_length=128)
    lease_expires_at: datetime | None = None
    started_at: datetime = Field(default_factory=now_utc)
    finished_at: datetime | None = None
    created_at: datetime = Field(default_factory=now_utc)


class CampaignWorkflowArtifact(SQLModel, table=True):
    __tablename__ = "campaign_workflow_artifact"
    __table_args__ = (
        UniqueConstraint(
            "run_id", "node_id", "input_hash", "output_hash", name="uq_campaign_artifact_version"
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    run_id: uuid.UUID = Field(
        foreign_key="campaign_workflow_run.id", index=True, ondelete="CASCADE"
    )
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    campaign_id: uuid.UUID = Field(foreign_key="campaign.id", index=True)
    generation_id: uuid.UUID = Field(
        foreign_key="campaign_country_generation.id", index=True
    )
    country_code: str = Field(foreign_key="country.alpha2_code", max_length=2)
    node_id: str = Field(max_length=64, index=True)
    schema_version: str = Field(max_length=32)
    input_hash: str = Field(max_length=64, index=True)
    output_hash: str = Field(max_length=64, index=True)
    payload: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    asset_refs: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list)
    )
    claims_refs: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list)
    )
    evidence_refs: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list)
    )
    warnings: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list)
    )
    created_at: datetime = Field(default_factory=now_utc)


class CampaignWorkflowArtifactEvidence(SQLModel, table=True):
    """Queryable source lineage for an immutable workflow artifact."""

    __tablename__ = "campaign_workflow_artifact_evidence"

    artifact_id: uuid.UUID = Field(
        foreign_key="campaign_workflow_artifact.id", primary_key=True, ondelete="CASCADE"
    )
    reference_kind: str = Field(primary_key=True, max_length=32)
    reference_id: str = Field(primary_key=True, max_length=128)
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    content_hash: str | None = Field(default=None, max_length=128)
    created_at: datetime = Field(default_factory=now_utc)


class CampaignWorkflowApproval(SQLModel, table=True):
    """Immutable human decision bound to one exact artifact version."""

    __tablename__ = "campaign_workflow_approval"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    run_id: uuid.UUID = Field(
        foreign_key="campaign_workflow_run.id", index=True, ondelete="CASCADE"
    )
    artifact_id: uuid.UUID = Field(
        foreign_key="campaign_workflow_artifact.id", index=True
    )
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    campaign_id: uuid.UUID = Field(foreign_key="campaign.id", index=True)
    generation_id: uuid.UUID = Field(
        foreign_key="campaign_country_generation.id", index=True
    )
    country_code: str = Field(foreign_key="country.alpha2_code", max_length=2)
    artifact_hash: str = Field(max_length=64, index=True)
    gate: str = Field(max_length=32)
    decision: str = Field(max_length=16)
    decided_by_user_id: uuid.UUID = Field(foreign_key="user.id", index=True)
    rationale: str | None = Field(default=None, max_length=2000)
    created_at: datetime = Field(default_factory=now_utc)


class CampaignWorkflowOutbox(SQLModel, table=True):
    """Durable, idempotent dispatch records consumed by Taskiq workers."""

    __tablename__ = "campaign_workflow_outbox"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_campaign_workflow_outbox_key"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    campaign_id: uuid.UUID = Field(foreign_key="campaign.id", index=True)
    generation_id: uuid.UUID = Field(
        foreign_key="campaign_country_generation.id", index=True
    )
    idempotency_key: str = Field(max_length=192)
    task_name: str = Field(max_length=128)
    payload: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    status: str = Field(default="pending", max_length=24, index=True)
    attempt: int = Field(default=0, ge=0)
    available_at: datetime = Field(default_factory=now_utc, index=True)
    lease_owner: str | None = Field(default=None, max_length=128)
    lease_expires_at: datetime | None = None
    last_error: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class CampaignWorkflowAttempt(SQLModel, table=True):
    __tablename__ = "campaign_workflow_attempt"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    run_id: uuid.UUID = Field(
        foreign_key="campaign_workflow_run.id", index=True, ondelete="CASCADE"
    )
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    campaign_id: uuid.UUID = Field(foreign_key="campaign.id", index=True)
    generation_id: uuid.UUID = Field(
        foreign_key="campaign_country_generation.id", index=True
    )
    country_code: str = Field(foreign_key="country.alpha2_code", max_length=2)
    node_id: str = Field(max_length=64, index=True)
    attempt: int = Field(ge=1)
    status: AttemptStatus = Field(sa_column=enum_col(AttemptStatus, "workflow_attempt_status"))
    input_hash: str = Field(max_length=64)
    output_hash: str | None = Field(default=None, max_length=64)
    input_artifact_ids: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list)
    )
    output_artifact_ids: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list)
    )
    provider: str | None = Field(default=None, max_length=64)
    model_version: str | None = Field(default=None, max_length=128)
    service_version: str | None = Field(default=None, max_length=64)
    prompt_id: str | None = Field(default=None, max_length=128)
    prompt_hash: str | None = Field(default=None, max_length=64)
    usage: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False, default=dict)
    )
    error: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    started_at: datetime = Field(default_factory=now_utc)
    finished_at: datetime | None = None
    elapsed_ms: int | None = Field(default=None, ge=0)


class CampaignWorkflowBudgetEntry(SQLModel, table=True):
    """Atomic reservation/usage ledger for per-run provider and research limits."""

    __tablename__ = "campaign_workflow_budget_entry"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    run_id: uuid.UUID = Field(
        foreign_key="campaign_workflow_run.id", index=True, ondelete="CASCADE"
    )
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    campaign_id: uuid.UUID = Field(foreign_key="campaign.id", index=True)
    generation_id: uuid.UUID = Field(
        foreign_key="campaign_country_generation.id", index=True
    )
    node_id: str = Field(max_length=64, index=True)
    resource: str = Field(max_length=32, index=True)
    reserved: int = Field(default=0, ge=0)
    consumed: int = Field(default=0, ge=0)
    status: str = Field(default="reserved", max_length=16)
    details: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column("metadata", JSON, nullable=False, default=dict),
    )
    created_at: datetime = Field(default_factory=now_utc)
    settled_at: datetime | None = None

