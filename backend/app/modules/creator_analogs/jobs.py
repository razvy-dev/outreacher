"""Background job entry points. Each failure marks the attempt FAILED with a safe code.

Logs carry ids and codes only: never emails, page text, prompts or keys.
"""

import logging
import traceback
import uuid
from collections.abc import Awaitable

from sqlmodel import Session

from app.core.database import engine
from app.core.exceptions import AppError
from app.modules.creator_analogs.pipeline_discovery import run_discovery as _discovery
from app.modules.creator_analogs.pipeline_drafts import (
    run_outreach_drafts as _drafts,
)
from app.modules.creator_analogs.pipeline_role import run_role_proposal as _role
from app.modules.creator_analogs.repository import CreatorAnalogsRepository

logger = logging.getLogger(__name__)


def fail_attempt(attempt_id: uuid.UUID, code: str, message: str) -> None:
    with Session(engine) as session:
        CreatorAnalogsRepository(session).fail_job(attempt_id, code, message)


async def _guarded(
    job: str, run_id: uuid.UUID, attempt_id: uuid.UUID, body: Awaitable[None]
) -> None:
    try:
        await body
    except AppError as exc:
        fail_attempt(attempt_id, exc.code, exc.message)
    except Exception as exc:
        # Never str(exc) or exc_info: DB and validation errors embed payload values.
        logger.error(
            "creator analogs job failed run=%s job=%s type=%s frames:\n%s",
            run_id,
            job,
            type(exc).__name__,
            "".join(traceback.format_tb(exc.__traceback__)),
        )
        fail_attempt(
            attempt_id, "creator_analogs_job_failed", "The job failed unexpectedly."
        )


async def run_role_proposal(
    run_id: uuid.UUID, attempt_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    await _guarded(
        "source_role", run_id, attempt_id, _role(run_id, attempt_id, user_id)
    )


async def run_discovery(
    run_id: uuid.UUID, attempt_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    await _guarded(
        "discovery", run_id, attempt_id, _discovery(run_id, attempt_id, user_id)
    )


async def run_outreach_drafts(
    run_id: uuid.UUID,
    attempt_id: uuid.UUID,
    candidate_ids: list[str],
    deliverables: str | None,
    usage_terms: str | None,
    regenerate: bool,
) -> None:
    await _guarded(
        "outreach_drafts",
        run_id,
        attempt_id,
        _drafts(
            run_id, attempt_id, candidate_ids, deliverables, usage_terms, regenerate
        ),
    )
