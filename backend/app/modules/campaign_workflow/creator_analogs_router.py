"""API routes for M6 source-creator role confirmation, analog discovery, scoring, and outreach drafts."""

import uuid

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentOrganization, CurrentUser, SessionDep
from app.modules.campaign_workflow.creator_analogs_schemas import (
    CreatorAnalogsOverview,
    CreatorDiscoverRequest,
    GenerateOutreachDraftsRequest,
    LinkCreatorLibraryResponse,
    ManualCreatorCandidateRequest,
    OutreachDraftsPayload,
    OutreachDraftUpdateRequest,
    SourceCreatorRoleConfirmRequest,
    SourceCreatorRolePayload,
)
from app.modules.campaign_workflow.creator_analogs_service import CreatorAnalogsService

router = APIRouter(prefix="/campaign-workflow-runs", tags=["campaign-workflow"])


@router.post("/initialize", response_model=list[uuid.UUID])
def initialize_campaign_workflow_runs(
    session: SessionDep,
    current_organization: CurrentOrganization,
    campaign_id: uuid.UUID = Query(...),
) -> list[uuid.UUID]:
    return CreatorAnalogsService(session).initialize_runs_for_campaign(
        campaign_id, current_organization
    )


@router.get("/{run_id}/creators", response_model=CreatorAnalogsOverview)
def get_creator_analogs_overview(
    run_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> CreatorAnalogsOverview:
    return CreatorAnalogsService(session).get_overview(run_id, current_organization)


@router.post(
    "/{run_id}/creators/source-role/extract",
    response_model=SourceCreatorRolePayload,
)
async def extract_source_creator_role(
    run_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> SourceCreatorRolePayload:
    return await CreatorAnalogsService(session).extract_source_creator_role(
        run_id, current_organization
    )


@router.post(
    "/{run_id}/creators/source-role/confirm",
    response_model=SourceCreatorRolePayload,
)
def confirm_source_creator_role(
    run_id: uuid.UUID,
    body: SourceCreatorRoleConfirmRequest,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> SourceCreatorRolePayload:
    return CreatorAnalogsService(session).confirm_source_creator_role(
        run_id, body, current_organization, current_user
    )


@router.post(
    "/{run_id}/creators/discover",
    response_model=CreatorAnalogsOverview,
)
async def discover_creator_analogs(
    run_id: uuid.UUID,
    body: CreatorDiscoverRequest,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> CreatorAnalogsOverview:
    return await CreatorAnalogsService(session).discover_and_score_analogs(
        run_id, body, current_organization, current_user
    )


@router.post(
    "/{run_id}/creators/manual",
    response_model=CreatorAnalogsOverview,
    status_code=status.HTTP_201_CREATED,
)
async def add_manual_creator_candidate(
    run_id: uuid.UUID,
    body: ManualCreatorCandidateRequest,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> CreatorAnalogsOverview:
    return await CreatorAnalogsService(session).add_manual_candidate(
        run_id, body, current_organization
    )


@router.post(
    "/{run_id}/creators/{candidate_id}/link-library",
    response_model=LinkCreatorLibraryResponse,
)
def link_creator_candidate_to_library(
    run_id: uuid.UUID,
    candidate_id: str,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> LinkCreatorLibraryResponse:
    return CreatorAnalogsService(session).link_candidate_to_library(
        run_id, candidate_id, current_organization
    )


@router.post(
    "/{run_id}/creators/outreach-drafts/generate",
    response_model=OutreachDraftsPayload,
)
async def generate_creator_outreach_drafts(
    run_id: uuid.UUID,
    body: GenerateOutreachDraftsRequest,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> OutreachDraftsPayload:
    return await CreatorAnalogsService(session).generate_outreach_drafts(
        run_id, body, current_organization
    )


@router.patch(
    "/{run_id}/creators/outreach-drafts/{draft_id}",
    response_model=OutreachDraftsPayload,
)
def update_creator_outreach_draft(
    run_id: uuid.UUID,
    draft_id: str,
    body: OutreachDraftUpdateRequest,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> OutreachDraftsPayload:
    return CreatorAnalogsService(session).update_outreach_draft(
        run_id, draft_id, body, current_organization, current_user
    )
