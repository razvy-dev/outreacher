import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from jwt.exceptions import InvalidTokenError
from mcp.server.auth.provider import AccessToken
from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.core.security import ALGORITHM
from app.modules.organization.enums import DeletionState
from app.modules.organization.repository import OrganizationRepository
from app.modules.users.repository import UserRepository

MCP_TOKEN_AUDIENCE = "outreacher-mcp"
MCP_KNOWLEDGE_READ_SCOPE = "knowledge:read"


def create_mcp_access_token(
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID,
    scopes: list[str] | None = None,
    expires_delta: timedelta = timedelta(minutes=5),
) -> str:
    granted_scopes = list(scopes) if scopes is not None else [MCP_KNOWLEDGE_READ_SCOPE]
    now = datetime.now(UTC)
    expire = now + expires_delta
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "org_id": str(organization_id),
        "scopes": granted_scopes,
        "aud": MCP_TOKEN_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def _decode_token_payload(token: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[ALGORITHM],
            audience=MCP_TOKEN_AUDIENCE,
        )
        if isinstance(payload, dict):
            return payload
        return None
    except InvalidTokenError:
        pass

    # Fallback: allow standard Outreacher user session JWTs without `aud` for external MCP clients.
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"verify_aud": False},
        )
    except InvalidTokenError:
        return None
    if not isinstance(payload, dict) or payload.get("aud") is not None:
        return None
    return payload


def _verify_principal_sync(token: str) -> AccessToken | None:
    payload = _decode_token_payload(token)
    if payload is None:
        return None

    raw_sub = payload.get("sub")
    if not isinstance(raw_sub, str):
        return None
    try:
        user_id = uuid.UUID(raw_sub)
    except ValueError:
        return None

    raw_org_id = payload.get("org_id")
    explicit_org_id: uuid.UUID | None = None
    if raw_org_id is not None:
        if not isinstance(raw_org_id, str):
            return None
        try:
            explicit_org_id = uuid.UUID(raw_org_id)
        except ValueError:
            return None

    raw_scopes = payload.get("scopes")
    if raw_scopes is None:
        scopes = [MCP_KNOWLEDGE_READ_SCOPE]
    elif isinstance(raw_scopes, list) and all(
        isinstance(item, str) for item in raw_scopes
    ):
        scopes = list(raw_scopes)
    else:
        return None

    raw_exp = payload.get("exp")
    expires_at = int(raw_exp) if isinstance(raw_exp, (int, float)) else None

    with Session(engine) as session:
        user = UserRepository(session).get_by_id(user_id)
        if user is None or not user.is_active:
            return None

        org_repo = OrganizationRepository(session)
        if explicit_org_id is not None:
            organization = org_repo.get_for_user(explicit_org_id, user.id)
        else:
            organization = org_repo.get_active_for_user(user.id)

        if (
            organization is None
            or organization.user_id != user.id
            or organization.deletion_state != DeletionState.ACTIVE
        ):
            return None

        resolved_user_id = str(user.id)
        resolved_org_id = str(organization.id)

    return AccessToken(
        token=token,
        client_id="outreacher-mcp-client",
        scopes=scopes,
        expires_at=expires_at,
        subject=resolved_user_id,
        claims={
            "user_id": resolved_user_id,
            "organization_id": resolved_org_id,
        },
    )


class OutreacherMcpTokenVerifier:
    """Verifies Bearer JWTs for the Outreacher MCP server against active DB principals."""

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token or not token.strip():
            return None
        return await asyncio.to_thread(_verify_principal_sync, token.strip())
