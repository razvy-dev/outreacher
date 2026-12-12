"""Add durable campaign workflow runs, artifacts, attempts, approvals, and outbox.

Revision ID: ce12a9f4b670
Revises: 8d4a2f6c1b90
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa


revision = "ce12a9f4b670"
down_revision = "8d4a2f6c1b90"
branch_labels = None
depends_on = None


def _index(table: str, column: str) -> None:
    op.create_index(f"ix_{table}_{column}", table, [column])


def upgrade() -> None:
    op.create_table(
        "campaign_workflow_run",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("generation_id", sa.Uuid(), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("budget", sa.JSON(), nullable=False),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False),
        sa.Column("config_version", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.Enum("running", "paused", "succeeded", "failed", "cancelled", name="workflow_status", native_enum=False),
            nullable=False,
        ),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("lease_owner", sa.String(length=128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaign.id"]),
        sa.ForeignKeyConstraint(["generation_id"], ["campaign_country_generation.id"]),
        sa.ForeignKeyConstraint(["country_code"], ["country.alpha2_code"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("generation_id", "input_hash", name="uq_campaign_run_input"),
    )
    for column in ("organization_id", "campaign_id", "generation_id", "input_hash"):
        _index("campaign_workflow_run", column)

    op.create_table(
        "campaign_workflow_artifact",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("generation_id", sa.Uuid(), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("node_id", sa.String(length=64), nullable=False),
        sa.Column("schema_version", sa.String(length=32), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("output_hash", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("asset_refs", sa.JSON(), nullable=False),
        sa.Column("claims_refs", sa.JSON(), nullable=False),
        sa.Column("evidence_refs", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["campaign_workflow_run.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaign.id"]),
        sa.ForeignKeyConstraint(["generation_id"], ["campaign_country_generation.id"]),
        sa.ForeignKeyConstraint(["country_code"], ["country.alpha2_code"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "node_id", "input_hash", "output_hash", name="uq_campaign_artifact_version"),
    )
    for column in ("run_id", "organization_id", "campaign_id", "generation_id", "node_id", "input_hash", "output_hash"):
        _index("campaign_workflow_artifact", column)

    op.create_table(
        "campaign_workflow_artifact_evidence",
        sa.Column("artifact_id", sa.Uuid(), nullable=False),
        sa.Column("reference_kind", sa.String(length=32), nullable=False),
        sa.Column("reference_id", sa.String(length=128), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("content_hash", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["artifact_id"], ["campaign_workflow_artifact.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.PrimaryKeyConstraint("artifact_id", "reference_kind", "reference_id"),
    )
    _index("campaign_workflow_artifact_evidence", "organization_id")

    op.create_table(
        "campaign_workflow_attempt",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("generation_id", sa.Uuid(), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("node_id", sa.String(length=64), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("status", sa.Enum("running", "succeeded", "failed", "skipped", name="workflow_attempt_status", native_enum=False), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("output_hash", sa.String(length=64), nullable=True),
        sa.Column("input_artifact_ids", sa.JSON(), nullable=False),
        sa.Column("output_artifact_ids", sa.JSON(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=True),
        sa.Column("model_version", sa.String(length=128), nullable=True),
        sa.Column("service_version", sa.String(length=64), nullable=True),
        sa.Column("prompt_id", sa.String(length=128), nullable=True),
        sa.Column("prompt_hash", sa.String(length=64), nullable=True),
        sa.Column("usage", sa.JSON(), nullable=False),
        sa.Column("error", sa.JSON(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("elapsed_ms", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["run_id"], ["campaign_workflow_run.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaign.id"]),
        sa.ForeignKeyConstraint(["generation_id"], ["campaign_country_generation.id"]),
        sa.ForeignKeyConstraint(["country_code"], ["country.alpha2_code"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("run_id", "organization_id", "campaign_id", "generation_id", "node_id"):
        _index("campaign_workflow_attempt", column)

    op.create_table(
        "campaign_workflow_budget_entry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("generation_id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.String(length=64), nullable=False),
        sa.Column("resource", sa.String(length=32), nullable=False),
        sa.Column("reserved", sa.Integer(), nullable=False),
        sa.Column("consumed", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["run_id"], ["campaign_workflow_run.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaign.id"]),
        sa.ForeignKeyConstraint(["generation_id"], ["campaign_country_generation.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("run_id", "organization_id", "campaign_id", "generation_id", "node_id", "resource"):
        _index("campaign_workflow_budget_entry", column)

    op.create_table(
        "campaign_workflow_approval",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("artifact_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("generation_id", sa.Uuid(), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("artifact_hash", sa.String(length=64), nullable=False),
        sa.Column("gate", sa.String(length=32), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("decided_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("rationale", sa.String(length=2000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["campaign_workflow_run.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["artifact_id"], ["campaign_workflow_artifact.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaign.id"]),
        sa.ForeignKeyConstraint(["generation_id"], ["campaign_country_generation.id"]),
        sa.ForeignKeyConstraint(["country_code"], ["country.alpha2_code"]),
        sa.ForeignKeyConstraint(["decided_by_user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("run_id", "artifact_id", "organization_id", "campaign_id", "generation_id", "artifact_hash", "decided_by_user_id"):
        _index("campaign_workflow_approval", column)

    op.create_table(
        "campaign_workflow_outbox",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("generation_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=192), nullable=False),
        sa.Column("task_name", sa.String(length=128), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_owner", sa.String(length=128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaign.id"]),
        sa.ForeignKeyConstraint(["generation_id"], ["campaign_country_generation.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_campaign_workflow_outbox_key"),
    )
    for column in ("organization_id", "campaign_id", "generation_id", "status", "available_at"):
        _index("campaign_workflow_outbox", column)


def downgrade() -> None:
    for table, columns in (
        ("campaign_workflow_outbox", ("available_at", "status", "generation_id", "campaign_id", "organization_id")),
        ("campaign_workflow_approval", ("decided_by_user_id", "artifact_hash", "generation_id", "campaign_id", "organization_id", "artifact_id", "run_id")),
        ("campaign_workflow_budget_entry", ("resource", "node_id", "generation_id", "campaign_id", "organization_id", "run_id")),
        ("campaign_workflow_attempt", ("node_id", "generation_id", "campaign_id", "organization_id", "run_id")),
        ("campaign_workflow_artifact_evidence", ("organization_id",)),
        ("campaign_workflow_artifact", ("output_hash", "input_hash", "node_id", "generation_id", "campaign_id", "organization_id", "run_id")),
        ("campaign_workflow_run", ("input_hash", "generation_id", "campaign_id", "organization_id")),
    ):
        for column in columns:
            op.drop_index(f"ix_{table}_{column}", table_name=table)
        op.drop_table(table)
