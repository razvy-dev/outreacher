import uuid

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentOrganization, CurrentUser, SessionDep
from app.modules.campaign_workflow.schemas import (
    CampaignWorkflowApprovalCreate,
    CampaignWorkflowApprovalPublic,
    CampaignWorkflowRunDetail,
    CampaignWorkflowRunsPublic,
)
from app.modules.campaign_workflow.service import CampaignWorkflowService

router = APIRouter(prefix="/campaign-workflow-runs", tags=["campaign-workflow"])


@router.get("/", response_model=CampaignWorkflowRunsPublic)
def list_campaign_workflow_runs(
    session: SessionDep,
    current_organization: CurrentOrganization,
    campaign_id: uuid.UUID = Query(),
) -> CampaignWorkflowRunsPublic:
    return CampaignWorkflowService(session).list_runs(campaign_id, current_organization)


@router.get("/{run_id}", response_model=CampaignWorkflowRunDetail)
def get_campaign_workflow_run(
    run_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> CampaignWorkflowRunDetail:
    return CampaignWorkflowService(session).get_run_detail(run_id, current_organization)


@router.post(
    "/{run_id}/approvals",
    response_model=CampaignWorkflowApprovalPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_campaign_workflow_approval(
    run_id: uuid.UUID,
    data: CampaignWorkflowApprovalCreate,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> CampaignWorkflowApprovalPublic:
    return CampaignWorkflowService(session).record_approval(
        run_id, data, current_organization, current_user
    )
