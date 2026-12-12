import os
import uuid

from fastapi import APIRouter, Request, status

from app.api.deps import CurrentOrganization, CurrentUser, SessionDep
from app.core.config import settings
from app.core.schemas import Message
from app.modules.chat.schemas import (
    ChatMessageCreate,
    ChatThreadCreate,
    ChatThreadDetail,
    ChatThreadPublic,
    ChatThreadsPublic,
    ChatThreadUpdate,
    ChatTurnResponse,
)
from app.modules.chat.service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


def _resolve_mcp_url(request: Request) -> str:
    if settings.MCP_SERVER_URL:
        return settings.MCP_SERVER_URL
    # behind a proxy (Railway) request.url.port is empty; the app listens on $PORT
    port = os.environ.get("PORT") or request.url.port or 8000
    return f"http://127.0.0.1:{port}/mcp/"


@router.get("/threads", response_model=ChatThreadsPublic)
def list_chat_threads(
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> ChatThreadsPublic:
    return ChatService(session).list_threads(current_organization)


@router.post(
    "/threads",
    response_model=ChatThreadPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_chat_thread(
    data: ChatThreadCreate,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> ChatThreadPublic:
    return ChatService(session).create_thread(
        data,
        current_organization,
        current_user,
    )


@router.get("/threads/{thread_id}", response_model=ChatThreadDetail)
def get_chat_thread(
    thread_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> ChatThreadDetail:
    return ChatService(session).get_thread(thread_id, current_organization)


@router.patch("/threads/{thread_id}", response_model=ChatThreadPublic)
def update_chat_thread(
    thread_id: uuid.UUID,
    data: ChatThreadUpdate,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> ChatThreadPublic:
    return ChatService(session).update_thread(
        thread_id,
        data,
        current_organization,
    )


@router.delete("/threads/{thread_id}", response_model=Message)
def delete_chat_thread(
    thread_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> Message:
    ChatService(session).delete_thread(thread_id, current_organization)
    return Message(message="Chat conversation deleted successfully")


@router.post(
    "/threads/{thread_id}/messages",
    response_model=ChatTurnResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_chat_message(
    thread_id: uuid.UUID,
    data: ChatMessageCreate,
    request: Request,
    session: SessionDep,
    current_organization: CurrentOrganization,
    current_user: CurrentUser,
) -> ChatTurnResponse:
    return await ChatService(session).send_message(
        thread_id,
        data,
        current_organization,
        current_user,
        mcp_url=_resolve_mcp_url(request),
    )
