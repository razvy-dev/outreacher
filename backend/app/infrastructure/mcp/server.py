import asyncio
import json
import logging
import uuid

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import AnyHttpUrl, ValidationError
from sqlmodel import Session
from starlette.applications import Starlette

from app.core.config import settings
from app.core.database import engine
from app.core.exceptions import AppError
from app.infrastructure.mcp.auth import (
    MCP_KNOWLEDGE_READ_SCOPE,
    OutreacherMcpTokenVerifier,
)
from app.modules.organization_knowledge.schemas import (
    OrganizationKnowledgeQuestion,
    OrganizationKnowledgeStatus,
)
from app.modules.organization_knowledge.service import OrganizationKnowledgeService
from app.modules.users.repository import UserRepository

logger = logging.getLogger(__name__)


def _extract_principal_ids() -> tuple[uuid.UUID, uuid.UUID]:
    access_token = get_access_token()
    if access_token is None or not access_token.claims:
        raise AppError(
            401,
            "mcp_unauthenticated",
            "Authenticated MCP session required.",
        )
    raw_user_id = access_token.claims.get("user_id")
    raw_org_id = access_token.claims.get("organization_id")
    if not isinstance(raw_user_id, str) or not isinstance(raw_org_id, str):
        raise AppError(
            401,
            "mcp_invalid_principal",
            "MCP token is missing user or organization scope.",
        )
    try:
        return uuid.UUID(raw_user_id), uuid.UUID(raw_org_id)
    except ValueError as exc:
        raise AppError(
            401,
            "mcp_invalid_principal",
            "MCP token carries malformed principal identifiers.",
        ) from exc


def _read_status_sync(
    user_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> OrganizationKnowledgeStatus:
    with Session(engine) as session:
        user = UserRepository(session).get(user_id)
        if user is None or not user.is_active:
            raise AppError(401, "mcp_unauthenticated", "User is not active.")
        return OrganizationKnowledgeService(session).status(organization_id, user)


def _format_tool_error(code: str, message: str) -> str:
    return json.dumps(
        {"ok": False, "error": {"code": code, "message": message}},
        ensure_ascii=False,
    )


def build_mcp_server() -> MCPServer:
    server = MCPServer(
        name="outreacher-organization-knowledge",
        title="Outreacher Organization Knowledge MCP",
        description=(
            "Scoped retrieval tools over the authenticated organization's profile, "
            "brand guidelines, ideal customer profiles, and products."
        ),
        version="0.1.0",
        auth=AuthSettings(
            issuer_url=AnyHttpUrl("http://localhost:8000"),
            resource_server_url=AnyHttpUrl("http://localhost:8000/mcp"),
            validate_token_resource=False,
            required_scopes=[MCP_KNOWLEDGE_READ_SCOPE],
        ),
        token_verifier=OutreacherMcpTokenVerifier(),
    )

    @server.tool(
        name="organization_knowledge_status",
        description=(
            "Check the current organization's RAG knowledge index status, revision, "
            "staleness (index_stale), source count, and indexed passage count."
        ),
    )
    async def organization_knowledge_status() -> str:
        try:
            user_id, organization_id = _extract_principal_ids()
            status_payload = await asyncio.to_thread(
                _read_status_sync,
                user_id,
                organization_id,
            )
            return json.dumps(
                {
                    "ok": True,
                    "status": status_payload.model_dump(mode="json"),
                },
                ensure_ascii=False,
            )
        except AppError as exc:
            return _format_tool_error(exc.code, exc.message)
        except Exception:
            logger.exception(
                "Unexpected failure in organization_knowledge_status MCP tool"
            )
            return _format_tool_error(
                "knowledge_status_failed",
                "Could not read the organization knowledge status.",
            )

    @server.tool(
        name="organization_knowledge_search",
        description=(
            "Semantic RAG search over the current organization's canonical records "
            "(organization details, profile & markets, brand voice & guidelines, "
            "ICPs, products & EUR price tiers, and attached PDF/Markdown brand guides). "
            "Returns ranked passages with passage_id, source_kind, source_title, locator, "
            "excerpt, and similarity score."
        ),
    )
    async def organization_knowledge_search(
        question: str,
        top_k: int = 6,
    ) -> str:
        try:
            user_id, organization_id = _extract_principal_ids()
            bounded_top_k = max(1, min(top_k, 20))
            query = OrganizationKnowledgeQuestion(
                question=question,
                top_k=bounded_top_k,
            )
        except ValidationError:
            return _format_tool_error(
                "invalid_question",
                "Provide a question with at least 3 non-space characters (max 2000).",
            )
        except AppError as exc:
            return _format_tool_error(exc.code, exc.message)

        try:
            with Session(engine) as session:
                user = UserRepository(session).get(user_id)
                if user is None or not user.is_active:
                    return _format_tool_error(
                        "mcp_unauthenticated",
                        "User is not active.",
                    )
                result = await OrganizationKnowledgeService(session).search(
                    organization_id,
                    query,
                    user,
                )
            return json.dumps(
                {
                    "ok": True,
                    "index_revision": result.index_revision,
                    "index_stale": result.index_stale,
                    "stale_sources_excluded": result.stale_sources_excluded,
                    "citations": [
                        citation.model_dump(mode="json")
                        for citation in result.citations
                    ],
                },
                ensure_ascii=False,
            )
        except AppError as exc:
            return _format_tool_error(exc.code, exc.message)
        except Exception:
            logger.exception(
                "Unexpected failure in organization_knowledge_search MCP tool"
            )
            return _format_tool_error(
                "knowledge_search_failed",
                "Could not search the organization knowledge index.",
            )

    return server


def build_mcp_http_app(server: MCPServer) -> Starlette:
    transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=list(settings.MCP_ALLOWED_HOSTS),
        allowed_origins=[
            "http://127.0.0.1:*",
            "http://localhost:*",
            "http://[::1]:*",
            settings.FRONTEND_HOST,
        ],
    )
    return server.streamable_http_app(
        streamable_http_path="/",
        transport_security=transport_security,
    )
