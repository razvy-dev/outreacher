"""HTTP-facing orchestration. Long work is enqueued; human edits are synchronous.

Every human edit appends a new immutable revision under a run lock and fails with
409 ``creator_analogs_stale`` when the caller's ``expected_artifact_id`` is behind.
"""

import uuid
from typing import Any

from sqlmodel import Session

from app.core.exceptions import AppError
from app.infrastructure.tasks.creator_analogs import enqueue_creator_analogs_job
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowArtifact,
    CampaignWorkflowRun,
)
from app.modules.creator_analogs.constants import (
    MAX_DISCOVERY_ATTEMPTS_PER_RUN,
    MAX_DRAFT_JOBS_PER_RUN,
    MAX_ROLE_PROPOSALS_PER_RUN,
    NODE_CANDIDATES,
    NODE_OUTREACH,
    NODE_SOURCE_ROLE,
    SCHEMA_CANDIDATES,
    SCHEMA_OUTREACH,
    SCHEMA_ROLE,
)
from app.modules.creator_analogs.drafts import apply_decision, apply_edit, replace_draft
from app.modules.creator_analogs.library import CreatorLibraryLinker
from app.modules.creator_analogs.overview import build_overview
from app.modules.creator_analogs.payloads import (
    now_utc,
    parse_artifact,
    require_confirmed_role,
)
from app.modules.creator_analogs.repository import (
    CreatorAnalogsRepository,
    new_input_hash,
)
from app.modules.creator_analogs.role_decision import build_role_decision
from app.modules.creator_analogs.schemas import (
    CandidateLibraryLink,
    CandidateUpdate,
    CreatorAnalogsJobAccepted,
    CreatorAnalogsOverview,
    CreatorCandidatesPayload,
    JobName,
    OutreachDraft,
    OutreachDraftDecision,
    OutreachDraftsGenerate,
    OutreachDraftsPayload,
    OutreachDraftUpdate,
    SourceCreatorRolePayload,
    SourceRoleDecision,
)
from app.modules.organization.models import Organization
from app.modules.users.models import User

_JOBS: dict[str, JobName] = {
    NODE_SOURCE_ROLE: "source_role",
    NODE_CANDIDATES: "discovery",
    NODE_OUTREACH: "outreach_drafts",
}


class CreatorAnalogsService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = CreatorAnalogsRepository(session)

    # ----------------------------------------------------------------- helpers

    def _run(
        self, run_id: uuid.UUID, organization: Organization
    ) -> CampaignWorkflowRun:
        return self.repository.get_owned_run(run_id, organization.id)

    def _overview(self, run: CampaignWorkflowRun) -> CreatorAnalogsOverview:
        self.session.refresh(run)
        return build_overview(self.repository, run)

    async def _start_job(
        self,
        run: CampaignWorkflowRun,
        node_id: str,
        user: User,
        *,
        max_attempts: int,
        limit_code: str,
        params: dict[str, Any] | None = None,
    ) -> CreatorAnalogsJobAccepted:
        previous = self.repository.latest(run.id, node_id)
        attempt = self.repository.claim_job(
            run,
            node_id,
            new_input_hash(node_id, "job", previous.id if previous else None),
            [previous.id] if previous else [],
            max_attempts,
            limit_code,
        )
        job = _JOBS[node_id]
        try:
            await enqueue_creator_analogs_job(
                job=job,
                run_id=run.id,
                attempt_id=attempt.id,
                user_id=user.id,
                params=params or {},
            )
        except Exception:
            self.repository.fail_job(
                attempt.id, "enqueue_failed", "The background queue is unavailable."
            )
            raise AppError(
                503,
                "creator_analogs_queue_unavailable",
                "The background worker is unavailable. Try again later.",
            ) from None
        return CreatorAnalogsJobAccepted(job=job, attempt_id=attempt.id)

    # -------------------------------------------------------------------- read

    def get_overview(
        self, run_id: uuid.UUID, organization: Organization
    ) -> CreatorAnalogsOverview:
        return build_overview(self.repository, self._run(run_id, organization))

    # ------------------------------------------------------------- source role

    async def start_role_proposal(
        self, run_id: uuid.UUID, organization: Organization, user: User
    ) -> CreatorAnalogsJobAccepted:
        return await self._start_job(
            self._run(run_id, organization),
            NODE_SOURCE_ROLE,
            user,
            max_attempts=MAX_ROLE_PROPOSALS_PER_RUN,
            limit_code="creator_analogs_limit_reached",
        )

    def decide_source_role(
        self,
        run_id: uuid.UUID,
        data: SourceRoleDecision,
        organization: Organization,
        user: User,
    ) -> CreatorAnalogsOverview:
        run = self._run(run_id, organization)
        latest = self.repository.latest(run.id, NODE_SOURCE_ROLE)
        payload, decision = build_role_decision(
            parse_artifact(latest, SourceCreatorRolePayload), data, user.id, now_utc()
        )
        self.repository.append_revision(
            run,
            NODE_SOURCE_ROLE,
            SCHEMA_ROLE,
            data.expected_artifact_id,
            lambda _latest: payload.model_dump(mode="json"),
            "decide",
            evidence_refs=latest.evidence_refs if latest else None,
            approval=(user.id, decision, data.note),
        )
        return self._overview(run)

    # --------------------------------------------------------------- discovery

    async def start_discovery(
        self, run_id: uuid.UUID, organization: Organization, user: User
    ) -> CreatorAnalogsJobAccepted:
        run = self._run(run_id, organization)
        require_confirmed_role(self.repository, run)
        return await self._start_job(
            run,
            NODE_CANDIDATES,
            user,
            max_attempts=MAX_DISCOVERY_ATTEMPTS_PER_RUN,
            limit_code="creator_discovery_limit_reached",
        )

    def _candidates(
        self, run: CampaignWorkflowRun
    ) -> tuple[CampaignWorkflowArtifact, CreatorCandidatesPayload]:
        artifact = self.repository.latest(run.id, NODE_CANDIDATES)
        payload = parse_artifact(artifact, CreatorCandidatesPayload)
        if artifact is None or payload is None:
            raise AppError(
                404, "creator_candidate_not_found", "Creator candidate not found."
            )
        return artifact, payload

    def _replace_candidate(
        self,
        run: CampaignWorkflowRun,
        candidate_id: str,
        expected: uuid.UUID,
        change: dict[str, Any],
        action: str,
    ) -> None:
        def build(latest: CampaignWorkflowArtifact | None) -> dict[str, Any]:
            payload = parse_artifact(latest, CreatorCandidatesPayload)
            if payload is None or all(
                c.candidate_id != candidate_id for c in payload.candidates
            ):
                raise AppError(
                    404, "creator_candidate_not_found", "Creator candidate not found."
                )
            updated = payload.model_copy(
                update={
                    "revision": payload.revision + 1,
                    "updated_at": now_utc(),
                    "candidates": [
                        c.model_copy(update=change)
                        if c.candidate_id == candidate_id
                        else c
                        for c in payload.candidates
                    ],
                }
            )
            return updated.model_dump(mode="json")

        latest = self.repository.latest(run.id, NODE_CANDIDATES)
        self.repository.append_revision(
            run,
            NODE_CANDIDATES,
            SCHEMA_CANDIDATES,
            expected,
            build,
            action,
            evidence_refs=latest.evidence_refs if latest else None,
        )

    def update_candidate(
        self,
        run_id: uuid.UUID,
        candidate_id: str,
        data: CandidateUpdate,
        organization: Organization,
        user: User,  # noqa: ARG002 - authenticated actor; edits are audited by revision
    ) -> CreatorAnalogsOverview:
        run = self._run(run_id, organization)
        self._replace_candidate(
            run,
            candidate_id,
            data.expected_artifact_id,
            {"dismissed": data.dismissed},
            "dismiss",
        )
        return self._overview(run)

    def link_candidate(
        self,
        run_id: uuid.UUID,
        candidate_id: str,
        data: CandidateLibraryLink,
        organization: Organization,
        user: User,  # noqa: ARG002
    ) -> CreatorAnalogsOverview:
        run = self._run(run_id, organization)
        artifact, payload = self._candidates(run)
        if artifact.id != data.expected_artifact_id:
            raise AppError(
                409,
                "creator_analogs_stale",
                "This data changed since you loaded it. Reload and try again.",
            )
        candidate = next(
            (c for c in payload.candidates if c.candidate_id == candidate_id), None
        )
        if candidate is None:
            raise AppError(
                404, "creator_candidate_not_found", "Creator candidate not found."
            )
        if candidate.linked_creator_id is not None:
            return self._overview(run)
        creator, existed = CreatorLibraryLinker(self.session).link(
            organization.id, run.id, candidate
        )
        self._replace_candidate(
            run,
            candidate_id,
            data.expected_artifact_id,
            {
                "linked_creator_id": creator.id,
                "library_match": "existing" if existed else "created",
            },
            "library_link",
        )
        return self._overview(run)

    # ---------------------------------------------------------- outreach drafts

    async def start_outreach_drafts(
        self,
        run_id: uuid.UUID,
        data: OutreachDraftsGenerate,
        organization: Organization,
        user: User,
    ) -> CreatorAnalogsJobAccepted:
        run = self._run(run_id, organization)
        role_artifact, _ = require_confirmed_role(self.repository, run)
        artifact = self.repository.latest(run.id, NODE_CANDIDATES)
        payload = parse_artifact(artifact, CreatorCandidatesPayload)
        if artifact is None or payload is None:
            raise AppError(
                409, "creator_candidates_stale", "Run candidate discovery first."
            )
        if artifact.id != data.expected_candidates_artifact_id:
            raise AppError(
                409,
                "creator_analogs_stale",
                "This data changed since you loaded it. Reload and try again.",
            )
        if payload.role_artifact_id != role_artifact.id:
            raise AppError(
                409,
                "creator_candidates_stale",
                "The source role changed after this search. Run discovery again.",
            )
        ids = list(dict.fromkeys(data.candidate_ids))
        live = {c.candidate_id for c in payload.candidates if not c.dismissed}
        if not ids or any(i not in live for i in ids):
            raise AppError(
                422,
                "creator_candidate_not_contactable",
                "Every selected candidate must be contactable and not dismissed.",
            )
        return await self._start_job(
            run,
            NODE_OUTREACH,
            user,
            max_attempts=MAX_DRAFT_JOBS_PER_RUN,
            limit_code="creator_analogs_limit_reached",
            params={
                "candidate_ids": ids,
                "requested_deliverables": data.requested_deliverables,
                "usage_rights_terms": data.usage_rights_terms,
                "regenerate": data.regenerate,
            },
        )

    def _edit_draft(
        self,
        run: CampaignWorkflowRun,
        draft_id: str,
        expected: uuid.UUID,
        change: Any,
    ) -> None:
        def build(latest: CampaignWorkflowArtifact | None) -> dict[str, Any]:
            payload = parse_artifact(latest, OutreachDraftsPayload)
            draft = (
                next((d for d in payload.drafts if d.draft_id == draft_id), None)
                if payload
                else None
            )
            if payload is None or draft is None:
                raise AppError(
                    404, "creator_outreach_draft_not_found", "Outreach draft not found."
                )
            return replace_draft(
                payload, change(draft), payload.revision + 1, now_utc()
            ).model_dump(mode="json")

        latest = self.repository.latest(run.id, NODE_OUTREACH)
        self.repository.append_revision(
            run,
            NODE_OUTREACH,
            SCHEMA_OUTREACH,
            expected,
            build,
            "draft_edit",
            evidence_refs=latest.evidence_refs if latest else None,
        )

    def update_draft(
        self,
        run_id: uuid.UUID,
        draft_id: str,
        data: OutreachDraftUpdate,
        organization: Organization,
        user: User,
    ) -> CreatorAnalogsOverview:
        run = self._run(run_id, organization)

        def change(draft: OutreachDraft) -> OutreachDraft:
            return apply_edit(
                draft, data.subject.strip(), data.body.strip(), user.id, now_utc()
            )

        self._edit_draft(run, draft_id, data.expected_artifact_id, change)
        return self._overview(run)

    def decide_draft(
        self,
        run_id: uuid.UUID,
        draft_id: str,
        data: OutreachDraftDecision,
        organization: Organization,
        user: User,
    ) -> CreatorAnalogsOverview:
        run = self._run(run_id, organization)
        if data.decision == "approved":
            overview = build_overview(self.repository, run)
            drafts = overview.outreach_drafts
            if drafts is not None and (
                drafts.stale or draft_id in drafts.stale_draft_ids
            ):
                raise AppError(
                    409,
                    "creator_outreach_draft_stale",
                    "This draft is out of date. Regenerate it before approving.",
                )

        def change(draft: OutreachDraft) -> OutreachDraft:
            return apply_decision(draft, data.decision, data.note, user.id, now_utc())

        self._edit_draft(run, draft_id, data.expected_artifact_id, change)
        return self._overview(run)
