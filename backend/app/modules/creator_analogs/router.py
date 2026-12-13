import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentOrganization, CurrentUser, SessionDep
from app.modules.creator_analogs.schemas import (
    CandidateLibraryLink,
    CandidateUpdate,
    CreatorAnalogsJobAccepted,
    CreatorAnalogsOverview,
    OutreachDraftDecision,
    OutreachDraftsGenerate,
    OutreachDraftUpdate,
    SourceRoleDecision,
)
from app.modules.creator_analogs.service import CreatorAnalogsService

# Shares the run URL space and the "campaign-workflow" tag so generated operation
# ids start with campaignWorkflow* and the existing refresh predicate covers them.
router = APIRouter(prefix="/campaign-workflow-runs", tags=["campaign-workflow"])

_BASE = "/{run_id}/creator-analogs"


@router.get(_BASE, response_model=CreatorAnalogsOverview)
def get_creator_analogs(
    run_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> CreatorAnalogsOverview:
    return CreatorAnalogsService(session).get_overview(run_id, current_organization)


@router.post(
    f"{_BASE}/source-role/proposal",
    response_model=CreatorAnalogsJobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def propose_source_creator_role(
    run_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> CreatorAnalogsJobAccepted:
    return await CreatorAnalogsService(session).start_role_proposal(
        run_id, current_organization, current_user
    )


@router.post(f"{_BASE}/source-role/decision", response_model=CreatorAnalogsOverview)
def decide_source_creator_role(
    run_id: uuid.UUID,
    data: SourceRoleDecision,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> CreatorAnalogsOverview:
    return CreatorAnalogsService(session).decide_source_role(
        run_id, data, current_organization, current_user
    )


@router.post(
    f"{_BASE}/discovery",
    response_model=CreatorAnalogsJobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_creator_discovery(
    run_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> CreatorAnalogsJobAccepted:
    return await CreatorAnalogsService(session).start_discovery(
        run_id, current_organization, current_user
    )


@router.patch(
    f"{_BASE}/candidates/{{candidate_id}}", response_model=CreatorAnalogsOverview
)
def update_creator_candidate(
    run_id: uuid.UUID,
    candidate_id: str,
    data: CandidateUpdate,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> CreatorAnalogsOverview:
    return CreatorAnalogsService(session).update_candidate(
        run_id, candidate_id, data, current_organization, current_user
    )


@router.post(
    f"{_BASE}/candidates/{{candidate_id}}/library-link",
    response_model=CreatorAnalogsOverview,
)
def link_creator_candidate_to_library(
    run_id: uuid.UUID,
    candidate_id: str,
    data: CandidateLibraryLink,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> CreatorAnalogsOverview:
    return CreatorAnalogsService(session).link_candidate(
        run_id, candidate_id, data, current_organization, current_user
    )


@router.post(
    f"{_BASE}/outreach-drafts",
    response_model=CreatorAnalogsJobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def generate_creator_outreach_drafts(
    run_id: uuid.UUID,
    data: OutreachDraftsGenerate,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> CreatorAnalogsJobAccepted:
    return await CreatorAnalogsService(session).start_outreach_drafts(
        run_id, data, current_organization, current_user
    )


@router.patch(
    f"{_BASE}/outreach-drafts/{{draft_id}}", response_model=CreatorAnalogsOverview
)
def update_creator_outreach_draft(
    run_id: uuid.UUID,
    draft_id: str,
    data: OutreachDraftUpdate,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> CreatorAnalogsOverview:
    return CreatorAnalogsService(session).update_draft(
        run_id, draft_id, data, current_organization, current_user
    )


@router.post(
    f"{_BASE}/outreach-drafts/{{draft_id}}/decision",
    response_model=CreatorAnalogsOverview,
)
def decide_creator_outreach_draft(
    run_id: uuid.UUID,
    draft_id: str,
    data: OutreachDraftDecision,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> CreatorAnalogsOverview:
    return CreatorAnalogsService(session).decide_draft(
        run_id, draft_id, data, current_organization, current_user
    )
