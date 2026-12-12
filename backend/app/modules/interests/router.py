from fastapi import APIRouter, Depends

from app.api.deps import SessionDep, get_current_active_superuser, get_current_user
from app.modules.interests.schemas import (
    EmbeddingsRefreshResult,
    InterestMatchRequest,
    InterestMatchResult,
)
from app.modules.interests.service import InterestsService

router = APIRouter(prefix="/interests", tags=["interests"])


@router.post(
    "/roles/embeddings/refresh",
    response_model=EmbeddingsRefreshResult,
    dependencies=[Depends(get_current_active_superuser)],
)
async def refresh_role_embeddings(session: SessionDep) -> EmbeddingsRefreshResult:
    """Recompute interest role embeddings for the configured model (admin)."""
    return await InterestsService(session).refresh_role_embeddings()


@router.post(
    "/match",
    response_model=InterestMatchResult,
    dependencies=[Depends(get_current_user)],
)
def match_interests(
    request: InterestMatchRequest,
    session: SessionDep,
) -> InterestMatchResult:
    """Rank target-country equivalents for a source interest (qualitative)."""
    return InterestsService(session).match_interests(request)
