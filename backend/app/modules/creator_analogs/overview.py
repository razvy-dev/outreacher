"""Assemble the overview the UI polls: artifacts, job state, gates and staleness."""

import uuid
from datetime import UTC, datetime

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.models import (
    AttemptStatus,
    CampaignWorkflowArtifact,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
)
from app.modules.creator_analogs.constants import (
    ANALOGY_DISCLAIMER,
    CATEGORY_LABELS,
    JOB_STALE_SECONDS,
    MAX_DISCOVERY_ATTEMPTS_PER_RUN,
    NODE_CANDIDATES,
    NODE_OUTREACH,
    NODE_SOURCE_ROLE,
    REVIEW_NOTE,
)
from app.modules.creator_analogs.drafts import stale_draft_ids
from app.modules.creator_analogs.payloads import parse_artifact, require_confirmed_role
from app.modules.creator_analogs.repository import CreatorAnalogsRepository, aware
from app.modules.creator_analogs.schemas import (
    CandidatesArtifact,
    CreatorAnalogsGates,
    CreatorAnalogsJobs,
    CreatorAnalogsOverview,
    CreatorCandidatesPayload,
    JobState,
    OutreachDraftsArtifact,
    OutreachDraftsPayload,
    SourceCreatorRolePayload,
    SourceRoleArtifact,
)

INVALID = "stored_result_invalid"


def _job_state(
    attempt: CampaignWorkflowAttempt | None,
    artifact: CampaignWorkflowArtifact | None,
    valid: bool,
) -> JobState:
    if attempt is None:
        state = JobState(status="idle")
    elif attempt.status == AttemptStatus.RUNNING:
        age = (datetime.now(UTC) - aware(attempt.started_at)).total_seconds()
        if age >= JOB_STALE_SECONDS:
            state = JobState(
                status="failed",
                attempt_id=attempt.id,
                started_at=attempt.started_at,
                error_code="job_timeout",
                error_message="The job did not finish in time.",
            )
        else:
            state = JobState(
                status="running", attempt_id=attempt.id, started_at=attempt.started_at
            )
    elif attempt.status == AttemptStatus.FAILED:
        error = attempt.error or {}
        state = JobState(
            status="failed",
            attempt_id=attempt.id,
            started_at=attempt.started_at,
            finished_at=attempt.finished_at,
            error_code=str(error.get("code") or "job_failed"),
            error_message=str(error.get("message") or "The job failed."),
        )
    elif attempt.status == AttemptStatus.SUCCEEDED:
        state = JobState(
            status="succeeded",
            attempt_id=attempt.id,
            started_at=attempt.started_at,
            finished_at=attempt.finished_at,
        )
    else:
        state = JobState(status="idle")
    if artifact is not None and not valid and state.status != "running":
        return JobState(
            status="failed",
            attempt_id=state.attempt_id,
            started_at=state.started_at,
            finished_at=state.finished_at,
            error_code=INVALID,
            error_message="The stored result could not be read.",
        )
    return state


def _with_outdated_sources(
    repo: CreatorAnalogsRepository,
    run: CampaignWorkflowRun,
    drafts: OutreachDraftsPayload,
    confirmed_id: uuid.UUID | None,
    stale_ids: list[str],
) -> list[str]:
    """Also flag drafts written against candidates built for another source role.

    ``merge_generated`` stamps the whole payload with the newest role id even when
    only one draft was regenerated, so each draft's own candidates artifact says
    which role it was really written for.
    """
    role_by_artifact: dict[uuid.UUID, uuid.UUID | None] = {}
    stale = set(stale_ids)
    for draft in drafts.drafts:
        source_id = draft.candidates_artifact_id
        if draft.draft_id in stale:
            continue
        if source_id not in role_by_artifact:
            artifact = repo.session.get(CampaignWorkflowArtifact, source_id)
            payload = (
                parse_artifact(artifact, CreatorCandidatesPayload)
                if artifact is not None and artifact.run_id == run.id
                else None
            )
            role_by_artifact[source_id] = (
                payload.role_artifact_id if payload is not None else None
            )
        if role_by_artifact[source_id] != confirmed_id:
            stale.add(draft.draft_id)
    return [d.draft_id for d in drafts.drafts if d.draft_id in stale]


def build_overview(
    repo: CreatorAnalogsRepository, run: CampaignWorkflowRun
) -> CreatorAnalogsOverview:
    snapshot = run.snapshot
    ca01 = repo.latest(run.id, NODE_SOURCE_ROLE)
    ca02 = repo.latest(run.id, NODE_CANDIDATES)
    ca03 = repo.latest(run.id, NODE_OUTREACH)
    role = parse_artifact(ca01, SourceCreatorRolePayload)
    candidates = parse_artifact(ca02, CreatorCandidatesPayload)
    drafts = parse_artifact(ca03, OutreachDraftsPayload)
    attempts = {
        node: repo.latest_attempt(run.id, node)
        for node in (NODE_SOURCE_ROLE, NODE_CANDIDATES, NODE_OUTREACH)
    }
    jobs = CreatorAnalogsJobs(
        source_role=_job_state(attempts[NODE_SOURCE_ROLE], ca01, role is not None),
        discovery=_job_state(attempts[NODE_CANDIDATES], ca02, candidates is not None),
        outreach_drafts=_job_state(attempts[NODE_OUTREACH], ca03, drafts is not None),
    )

    confirmed_id = None
    role_block: str | None = None
    try:
        confirmed, _ = require_confirmed_role(repo, run)
        confirmed_id = confirmed.id
    except AppError as exc:
        role_block = exc.code
    discovery_attempts = repo.count_attempts(run.id, NODE_CANDIDATES)

    discovery_block = role_block
    if discovery_block is None and jobs.discovery.status == "running":
        discovery_block = "creator_analogs_job_running"
    if discovery_block is None and discovery_attempts >= MAX_DISCOVERY_ATTEMPTS_PER_RUN:
        discovery_block = "creator_discovery_limit_reached"

    candidates_stale = (
        candidates is not None and candidates.role_artifact_id != confirmed_id
    )
    drafts_block: str | None = None
    if candidates is None or not any(not c.dismissed for c in candidates.candidates):
        drafts_block = "no_candidates"
    elif candidates_stale:
        drafts_block = "creator_candidates_stale"
    elif jobs.outreach_drafts.status == "running":
        drafts_block = "creator_analogs_job_running"

    drafts_stale = drafts is not None and drafts.role_artifact_id != confirmed_id
    stale_ids = (
        [d.draft_id for d in drafts.drafts]
        if drafts is not None and drafts_stale
        else stale_draft_ids(drafts, candidates)
        if drafts is not None
        else []
    )
    if drafts is not None and not drafts_stale:
        stale_ids = _with_outdated_sources(repo, run, drafts, confirmed_id, stale_ids)
    return CreatorAnalogsOverview(
        run_id=run.id,
        campaign_id=run.campaign_id,
        target_country_code=run.country_code,
        target_country_name=str(
            snapshot.get("target_country_name") or run.country_code
        ),
        source_country_name=str(snapshot.get("source_country_name") or ""),
        target_language_code=snapshot.get("target_language_code"),
        source_role=(
            SourceRoleArtifact(
                artifact_id=ca01.id,
                output_hash=ca01.output_hash,
                created_at=ca01.created_at,
                payload=role,
            )
            if ca01 is not None and role is not None
            else None
        ),
        candidates=(
            CandidatesArtifact(
                artifact_id=ca02.id,
                output_hash=ca02.output_hash,
                created_at=ca02.created_at,
                stale=candidates_stale,
                payload=candidates,
            )
            if ca02 is not None and candidates is not None
            else None
        ),
        outreach_drafts=(
            OutreachDraftsArtifact(
                artifact_id=ca03.id,
                output_hash=ca03.output_hash,
                created_at=ca03.created_at,
                stale=drafts_stale,
                stale_draft_ids=stale_ids,
                payload=drafts,
            )
            if ca03 is not None and drafts is not None
            else None
        ),
        jobs=jobs,
        gates=CreatorAnalogsGates(
            discovery_allowed=discovery_block is None,
            discovery_blocked_code=discovery_block,
            drafts_allowed=drafts_block is None,
            drafts_blocked_code=drafts_block,
            discovery_attempts_used=discovery_attempts,
            discovery_attempts_max=MAX_DISCOVERY_ATTEMPTS_PER_RUN,
        ),
        category_labels=dict(CATEGORY_LABELS),
        analogy_disclaimer=ANALOGY_DISCLAIMER,
        review_note=REVIEW_NOTE,
    )
