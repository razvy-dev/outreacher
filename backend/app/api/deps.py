from typing import Annotated

from fastapi import Depends
from fastapi.security import APIKeyCookie
from sqlmodel import Session

from app.core.config import settings
from app.core.database import get_session
from app.core.exceptions import AppError
from app.modules.auth.service import AuthService
from app.modules.organization.models import Organization
from app.modules.organization.service import OrganizationService
from app.modules.users.models import User

session_cookie = APIKeyCookie(
    name=settings.SESSION_COOKIE_NAME,
    auto_error=False,
)


SessionDep = Annotated[Session, Depends(get_session)]
TokenDep = Annotated[str | None, Depends(session_cookie)]


def get_current_user(
    session: SessionDep,
    token: TokenDep,
) -> User:
    return AuthService(session).resolve_session(token)


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_organization(
    session: SessionDep,
    current_user: CurrentUser,
) -> Organization:
    return OrganizationService(session).get_current_for_user(current_user)


CurrentOrganization = Annotated[Organization, Depends(get_current_organization)]


def get_current_active_superuser(current_user: CurrentUser) -> User:
    if not current_user.is_superuser:
        raise AppError(
            403,
            "insufficient_permissions",
            "The user doesn't have enough privileges",
        )
    return current_user
