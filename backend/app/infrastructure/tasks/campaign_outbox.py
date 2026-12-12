"""Durable, bounded outbox handling for country-scoped campaign jobs."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlmodel import Session, col, func, select

from app.core.config import settings
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowOutbox,
    CampaignWorkflowRun,
)
from app.modules.campaign.models import Campaign
from app.modules.campaign_internationalization.models import (
    CampaignCountryGeneration,
    CampaignCountryGenerationStatus,
)
from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization

PENDING = "pending"
DISPATCHING = "dispatching"
QUEUED = "queued"
PROCESSING = "processing"
SUCCEEDED = "succeeded"
FAILED = "failed"
CANCELLED = "cancelled"
ACTIVE_OUTBOX_STATUSES = (DISPATCHING, QUEUED, PROCESSING)
DISPATCH_LOCK_KEY = 0x4F5554424F58
COUNTRY_TASK_NAME = "campaign_internationalization.generate_country"
RESUME_TASK_NAME = "campaign_workflow.resume_run"


def queue_country_generation(
    session: Session, *, campaign_id: uuid.UUID, country_code: str
) -> CampaignWorkflowOutbox | None:
    """Persist one idempotent outbox row for an existing country generation."""
    normalized_country = country_code.strip().upper()
    generation = session.exec(
        select(CampaignCountryGeneration)
        .where(
            col(CampaignCountryGeneration.campaign_id) == campaign_id,
            col(CampaignCountryGeneration.country_code) == normalized_country,
        )
        .with_for_update()
    ).first()
    campaign = session.get(Campaign, campaign_id)
    if generation is None or campaign is None or campaign.source_campaign_id is None:
        return None
    if generation.status == CampaignCountryGenerationStatus.READY:
        return None
    organization = session.get(Organization, campaign.organization_id)
    if organization is None or organization.deletion_state != DeletionState.ACTIVE:
        return None
    key = f"campaign:{campaign_id}:country:{normalized_country}:generation:{generation.id}"
    row = session.exec(
        select(CampaignWorkflowOutbox)
        .where(col(CampaignWorkflowOutbox.idempotency_key) == key)
        .with_for_update()
    ).first()
    if row is None:
        row = CampaignWorkflowOutbox(
            organization_id=campaign.organization_id,
            campaign_id=campaign.id,
            generation_id=generation.id,
            idempotency_key=key,
            task_name="campaign_internationalization.generate_country",
            payload={
                "campaign_id": str(campaign.id),
                "country_code": normalized_country,
            },
            status=PENDING,
        )
        session.add(row)
    elif (
        row.status in (FAILED, CANCELLED)
        and generation.status != CampaignCountryGenerationStatus.READY
    ):
        row.status = PENDING
        row.attempt = 0
        row.available_at = datetime.now(UTC)
        row.lease_owner = None
        row.lease_expires_at = None
        row.last_error = None
        row.updated_at = datetime.now(UTC)
        session.add(row)
    elif (
        row.status == SUCCEEDED
        and generation.status != CampaignCountryGenerationStatus.READY
    ):
        row.status = PENDING
        row.attempt = 0
        row.available_at = datetime.now(UTC)
        row.last_error = None
        row.updated_at = datetime.now(UTC)
        session.add(row)
    session.commit()
    session.refresh(row)
    return row


def claim_dispatch_batch(
    session: Session, *, batch_size: int | None = None
) -> list[CampaignWorkflowOutbox]:
    """Claim pending jobs up to the configured global active-country bound."""
    # Serialize the count-and-claim transaction across scheduler and wakeup
    # processes so two dispatchers cannot spend the same concurrency slots.
    session.exec(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        params={"lock_key": DISPATCH_LOCK_KEY},
    )
    now = datetime.now(UTC)
    session.exec(
        CampaignWorkflowOutbox.__table__.update()
        .where(
            col(CampaignWorkflowOutbox.status).in_((DISPATCHING, QUEUED, PROCESSING)),
            col(CampaignWorkflowOutbox.lease_expires_at) < now,
        )
        .values(
            status=PENDING,
            lease_owner=None,
            lease_expires_at=None,
            available_at=now,
            updated_at=now,
        )
    )
    active = session.exec(
        select(func.count())
        .select_from(CampaignWorkflowOutbox)
        .where(col(CampaignWorkflowOutbox.status).in_(ACTIVE_OUTBOX_STATUSES))
    ).one()
    slots = max(0, settings.CAMPAIGN_WORKFLOW_MAX_ACTIVE_COUNTRIES - active)
    limit = min(
        slots,
        batch_size or settings.CAMPAIGN_WORKFLOW_DISPATCH_BATCH,
    )
    if limit <= 0:
        session.commit()
        return []
    rows = list(
        session.exec(
            select(CampaignWorkflowOutbox)
            .where(
                col(CampaignWorkflowOutbox.status) == PENDING,
                col(CampaignWorkflowOutbox.available_at) <= now,
            )
            .order_by(
                col(CampaignWorkflowOutbox.created_at), col(CampaignWorkflowOutbox.id)
            )
            .with_for_update(skip_locked=True)
            .limit(limit)
        ).all()
    )
    for row in rows:
        row.status = DISPATCHING
        row.lease_owner = "outbox-dispatcher"
        row.lease_expires_at = now + timedelta(
            seconds=min(60, settings.CAMPAIGN_WORKFLOW_LEASE_SECONDS)
        )
        row.updated_at = now
        session.add(row)
    session.commit()
    return rows


def mark_queued(session: Session, outbox_id: uuid.UUID) -> None:
    row = session.get(CampaignWorkflowOutbox, outbox_id)
    if row is None or row.status != DISPATCHING:
        return
    row.status = QUEUED
    row.lease_owner = None
    row.lease_expires_at = datetime.now(UTC) + timedelta(
        seconds=settings.CAMPAIGN_WORKFLOW_LEASE_SECONDS
    )
    row.updated_at = datetime.now(UTC)
    session.add(row)
    session.commit()


def mark_dispatch_failed(
    session: Session, outbox_id: uuid.UUID, *, error_code: str
) -> None:
    row = session.get(CampaignWorkflowOutbox, outbox_id)
    if row is None or row.status != DISPATCHING:
        return
    row.status = PENDING
    row.available_at = datetime.now(UTC) + timedelta(seconds=15)
    row.lease_owner = None
    row.lease_expires_at = None
    row.last_error = {"code": error_code[:64]}
    row.updated_at = datetime.now(UTC)
    session.add(row)
    session.commit()


def claim_country_job(
    session: Session, *, outbox_id: uuid.UUID
) -> CampaignWorkflowOutbox | None:
    """Atomically claim a queued delivery; duplicate messages become no-ops."""
    now = datetime.now(UTC)
    row = session.exec(
        select(CampaignWorkflowOutbox)
        .where(col(CampaignWorkflowOutbox.id) == outbox_id)
        .with_for_update()
    ).first()
    if row is None:
        return None
    if row.status == PROCESSING and row.lease_expires_at and row.lease_expires_at > now:
        session.commit()
        return None
    if row.status not in (DISPATCHING, QUEUED, PROCESSING):
        session.commit()
        return None
    row.status = PROCESSING
    row.attempt += 1
    row.lease_owner = f"campaign-worker:{uuid.uuid4()}"
    row.lease_expires_at = now + timedelta(
        seconds=settings.CAMPAIGN_WORKFLOW_LEASE_SECONDS
    )
    row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def finish_country_job(session: Session, outbox_id: uuid.UUID) -> None:
    row = session.get(CampaignWorkflowOutbox, outbox_id)
    if row is None:
        return
    row.status = SUCCEEDED
    row.lease_owner = None
    row.lease_expires_at = None
    row.last_error = None
    row.updated_at = datetime.now(UTC)
    session.add(row)
    session.commit()


def fail_country_job(
    session: Session, outbox_id: uuid.UUID, *, error_code: str
) -> bool:
    """Persist a bounded retry delay, returning True when retries remain."""
    row = session.get(CampaignWorkflowOutbox, outbox_id)
    if row is None:
        return False
    now = datetime.now(UTC)
    retry = row.attempt < settings.CAMPAIGN_WORKFLOW_MAX_ATTEMPTS
    row.status = PENDING if retry else FAILED
    row.available_at = now + timedelta(
        seconds=min(300, 10 * (2 ** max(0, row.attempt - 1)))
    )
    row.lease_owner = None
    row.lease_expires_at = None
    row.last_error = {"code": error_code[:64]}
    row.updated_at = now
    session.add(row)
    session.commit()
    return retry


def cancel_country_job(session: Session, outbox_id: uuid.UUID, *, reason: str) -> None:
    row = session.get(CampaignWorkflowOutbox, outbox_id)
    if row is None:
        return
    row.status = CANCELLED
    row.lease_owner = None
    row.lease_expires_at = None
    row.last_error = {"code": reason[:64]}
    row.updated_at = datetime.now(UTC)
    session.add(row)
    session.commit()


def add_run_resume(
    session: Session, *, run: CampaignWorkflowRun, approval_id: uuid.UUID
) -> CampaignWorkflowOutbox:
    """Stage (no commit) one idempotent resume delivery for an approved gate.

    The caller commits it in the same transaction as the approval; the
    scheduled dispatcher then hands it to ``resume_campaign_workflow_run``.
    """
    key = f"resume:{run.id}:{approval_id}"
    existing = session.exec(
        select(CampaignWorkflowOutbox).where(
            col(CampaignWorkflowOutbox.idempotency_key) == key
        )
    ).first()
    if existing is not None:
        return existing
    row = CampaignWorkflowOutbox(
        organization_id=run.organization_id,
        campaign_id=run.campaign_id,
        generation_id=run.generation_id,
        idempotency_key=key,
        task_name=RESUME_TASK_NAME,
        payload={"run_id": str(run.id), "approval_id": str(approval_id)},
        status=PENDING,
    )
    session.add(row)
    return row
