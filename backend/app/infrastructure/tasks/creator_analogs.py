"""Taskiq entry for creator-analog jobs (source role, discovery, outreach drafts).

``max_retries=0``: a retry would repeat paid web searches and model calls; the
user restarts a failed step explicitly. The job bodies are imported lazily so the
HTTP service can import this module without a dependency cycle.
"""

import json
import uuid
from typing import Any

from app.infrastructure.tasks.broker import broker


@broker.task(task_name="creator_analogs.run_job", retry_on_error=False, max_retries=0)
async def run_creator_analogs_job(
    job: str, run_id: str, attempt_id: str, user_id: str, params_json: str = "{}"
) -> None:
    from app.modules.creator_analogs import jobs

    run, attempt, user = uuid.UUID(run_id), uuid.UUID(attempt_id), uuid.UUID(user_id)
    params: dict[str, Any] = json.loads(params_json)
    if job == "source_role":
        await jobs.run_role_proposal(run, attempt, user)
    elif job == "discovery":
        await jobs.run_discovery(run, attempt, user)
    elif job == "outreach_drafts":
        await jobs.run_outreach_drafts(
            run,
            attempt,
            list(params.get("candidate_ids") or []),
            params.get("requested_deliverables"),
            params.get("usage_rights_terms"),
            bool(params.get("regenerate")),
        )
    else:
        jobs.fail_attempt(attempt, "unknown_job", "Unknown job type.")


async def enqueue_creator_analogs_job(
    *,
    job: str,
    run_id: uuid.UUID,
    attempt_id: uuid.UUID,
    user_id: uuid.UUID,
    params: dict[str, Any],
) -> None:
    await run_creator_analogs_job.kiq(
        job, str(run_id), str(attempt_id), str(user_id), json.dumps(params)
    )
