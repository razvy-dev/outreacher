import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, SessionDep
from app.modules.organization_knowledge.schemas import (
    OrganizationKnowledgeAnswer,
    OrganizationKnowledgeQuestion,
    OrganizationKnowledgeSearchResult,
    OrganizationKnowledgeStatus,
)
from app.modules.organization_knowledge.service import OrganizationKnowledgeService

router = APIRouter(prefix="/organizations", tags=["organization knowledge"])


@router.get(
    "/{organization_id}/knowledge",
    response_model=OrganizationKnowledgeStatus,
)
def get_organization_knowledge_status(
    organization_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> OrganizationKnowledgeStatus:
    return OrganizationKnowledgeService(session).status(organization_id, current_user)


@router.post(
    "/{organization_id}/knowledge/refresh",
    response_model=OrganizationKnowledgeStatus,
    status_code=status.HTTP_200_OK,
)
async def refresh_organization_knowledge(
    organization_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser,
) -> OrganizationKnowledgeStatus:
    return await OrganizationKnowledgeService(session).refresh(
        organization_id, current_user
    )


@router.post(
    "/{organization_id}/knowledge/search",
    response_model=OrganizationKnowledgeSearchResult,
)
async def search_organization_knowledge(
    organization_id: uuid.UUID,
    question: OrganizationKnowledgeQuestion,
    session: SessionDep,
    current_user: CurrentUser,
) -> OrganizationKnowledgeSearchResult:
    return await OrganizationKnowledgeService(session).search(
        organization_id, question, current_user
    )


@router.post(
    "/{organization_id}/knowledge/ask",
    response_model=OrganizationKnowledgeAnswer,
)
async def ask_organization_knowledge(
    organization_id: uuid.UUID,
    question: OrganizationKnowledgeQuestion,
    session: SessionDep,
    current_user: CurrentUser,
) -> OrganizationKnowledgeAnswer:
    return await OrganizationKnowledgeService(session).ask(
        organization_id, question, current_user
    )
