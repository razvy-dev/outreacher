import uuid

from sqlmodel import Session, col, func, select

from app.modules.chat.models import ChatMessage, ChatThread


class ChatRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_threads(
        self,
        organization_id: uuid.UUID,
        *,
        limit: int = 50,
    ) -> tuple[list[ChatThread], int]:
        count = self.session.exec(
            select(func.count())
            .select_from(ChatThread)
            .where(col(ChatThread.organization_id) == organization_id)
        ).one()
        statement = (
            select(ChatThread)
            .where(col(ChatThread.organization_id) == organization_id)
            .order_by(
                col(ChatThread.updated_at).desc(),
                col(ChatThread.created_at).desc(),
            )
            .limit(limit)
        )
        return list(self.session.exec(statement).all()), count

    def get_thread(
        self,
        thread_id: uuid.UUID,
        organization_id: uuid.UUID,
    ) -> ChatThread | None:
        statement = select(ChatThread).where(
            col(ChatThread.id) == thread_id,
            col(ChatThread.organization_id) == organization_id,
        )
        return self.session.exec(statement).first()

    def save_thread(self, thread: ChatThread) -> ChatThread:
        self.session.add(thread)
        self.session.commit()
        self.session.refresh(thread)
        return thread

    def delete_thread(self, thread: ChatThread) -> None:
        messages = list(
            self.session.exec(
                select(ChatMessage).where(col(ChatMessage.thread_id) == thread.id)
            ).all()
        )
        for message in messages:
            self.session.delete(message)
        self.session.delete(thread)
        self.session.commit()

    def list_messages(
        self,
        thread_id: uuid.UUID,
        organization_id: uuid.UUID,
        *,
        limit: int = 200,
    ) -> list[ChatMessage]:
        statement = (
            select(ChatMessage)
            .where(
                col(ChatMessage.thread_id) == thread_id,
                col(ChatMessage.organization_id) == organization_id,
            )
            .order_by(
                col(ChatMessage.created_at).asc(),
                col(ChatMessage.id).asc(),
            )
            .limit(limit)
        )
        return list(self.session.exec(statement).all())

    def get_thread_stats(
        self,
        organization_id: uuid.UUID,
        thread_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, tuple[int, str | None]]:
        if not thread_ids:
            return {}
        counts_rows = self.session.exec(
            select(ChatMessage.thread_id, func.count())
            .where(
                col(ChatMessage.organization_id) == organization_id,
                col(ChatMessage.thread_id).in_(thread_ids),
            )
            .group_by(col(ChatMessage.thread_id))
        ).all()
        counts = {row[0]: int(row[1]) for row in counts_rows}

        messages = self.session.exec(
            select(ChatMessage)
            .where(
                col(ChatMessage.organization_id) == organization_id,
                col(ChatMessage.thread_id).in_(thread_ids),
            )
            .order_by(
                col(ChatMessage.created_at).desc(),
                col(ChatMessage.id).desc(),
            )
        ).all()
        latest_preview: dict[uuid.UUID, str] = {}
        for message in messages:
            if message.thread_id not in latest_preview:
                latest_preview[message.thread_id] = _preview_text(message.content)

        return {
            thread_id: (counts.get(thread_id, 0), latest_preview.get(thread_id))
            for thread_id in thread_ids
        }

    def save_turn(
        self,
        *,
        thread: ChatThread,
        user_message: ChatMessage,
        assistant_message: ChatMessage,
    ) -> tuple[ChatThread, ChatMessage, ChatMessage]:
        self.session.add(thread)
        self.session.add(user_message)
        self.session.add(assistant_message)
        self.session.commit()
        self.session.refresh(thread)
        self.session.refresh(user_message)
        self.session.refresh(assistant_message)
        return thread, user_message, assistant_message


def _preview_text(content: str, *, max_chars: int = 120) -> str:
    collapsed = " ".join(content.split())
    if len(collapsed) <= max_chars:
        return collapsed
    return f"{collapsed[: max_chars - 1].rstrip()}…"
