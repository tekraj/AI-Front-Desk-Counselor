"""Live chat: visitor sessions from college websites and staff responses.

AI responses are out of scope for this phase; future agents post through the
internal API (sender_type=agent) and consume ``chat.*`` events from the stream.
"""

from __future__ import annotations

import builtins
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from frontdesk_db.enums import ChatSenderType, ChatStatus, HandledBy, UserStatus
from frontdesk_db.models import ChatMessage, ChatSession, User
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, UnauthorizedError
from app.core.logging import get_logger
from app.core.permissions import Permission, has_permission
from app.core.security import constant_time_equals, generate_secret, sha256_hex
from app.integrations.event_bus import EventBus, get_event_bus
from app.repositories.chat import ChatMessageRepository, ChatSessionRepository
from app.repositories.user import UserRepository
from app.schemas.chat import ChatMessageRead, ChatSessionRead, ChatStats, PublicChatStart

logger = get_logger(__name__)


def _today_start() -> datetime:
    now = datetime.now(UTC)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


class ChatService:
    def __init__(self, session: AsyncSession, events: EventBus | None = None) -> None:
        self.session = session
        self.sessions = ChatSessionRepository(session)
        self.messages = ChatMessageRepository(session)
        self.events = events or get_event_bus()

    # ------------------------------------------------------------------ visitor
    async def start_public_session(
        self, data: PublicChatStart, *, origin: str | None, ip: str | None, user_agent: str | None
    ) -> tuple[ChatSession, str]:
        visitor_token = generate_secret(24)
        chat = ChatSession(
            visitor_name=data.visitor_name,
            visitor_email=str(data.visitor_email) if data.visitor_email else None,
            visitor_phone=data.visitor_phone,
            visitor_token_hash=sha256_hex(visitor_token),
            source_site=data.site or origin,
            source_url=data.page_url,
            language=data.language,
            status=ChatStatus.WAITING,
            handled_by=HandledBy.HUMAN,
            client_metadata={"ip": ip, "user_agent": (user_agent or "")[:300], "origin": origin},
        )
        await self.sessions.add(chat)
        await self.session.commit()
        await self.events.publish("chat.session.created", self._session_event(chat))
        if data.initial_message:
            await self.add_message(
                chat, ChatSenderType.VISITOR, data.initial_message, sender_name=data.visitor_name
            )
        logger.info("chat_session_started", session_id=str(chat.id), site=chat.source_site)
        return chat, visitor_token

    async def get_for_visitor(
        self, session_id: uuid.UUID, visitor_token: str | None
    ) -> ChatSession:
        chat = await self.sessions.get(session_id)
        if (
            chat is None
            or not visitor_token
            or not constant_time_equals(chat.visitor_token_hash, sha256_hex(visitor_token))
        ):
            # Same error for missing/invalid to avoid session enumeration.
            raise UnauthorizedError("Invalid chat session credentials", code="invalid_visitor")
        return chat

    async def visitor_message(self, chat: ChatSession, content: str) -> ChatMessage:
        if chat.status == ChatStatus.CLOSED:
            # A returning visitor reopens the conversation.
            chat.status = ChatStatus.ACTIVE if chat.assigned_to_id else ChatStatus.WAITING
            chat.closed_at = None
        return await self.add_message(
            chat, ChatSenderType.VISITOR, content, sender_name=chat.visitor_name
        )

    async def visitor_close(self, chat: ChatSession) -> ChatSession:
        if chat.status != ChatStatus.CLOSED:
            await self.add_message(chat, ChatSenderType.SYSTEM, "Visitor ended the chat.")
            chat.status = ChatStatus.CLOSED
            chat.closed_at = datetime.now(UTC)
            await self.session.commit()
            await self._publish_updated(chat)
        return chat

    # -------------------------------------------------------------------- staff
    async def get(self, session_id: uuid.UUID) -> ChatSession:
        chat = await self.sessions.get(session_id)
        if chat is None:
            raise NotFoundError("Chat session not found")
        return chat

    async def list(
        self,
        *,
        status: ChatStatus | None,
        mine_user: User | None,
        unassigned: bool,
        search: str | None,
        offset: int,
        limit: int,
    ) -> tuple[Sequence[ChatSession], int]:
        return await self.sessions.search(
            status=status,
            assigned_to_id=mine_user.id if mine_user else None,
            unassigned=unassigned,
            search=search,
            offset=offset,
            limit=limit,
        )

    async def history(
        self, session_id: uuid.UUID, *, before: datetime | None = None, limit: int = 50
    ) -> builtins.list[ChatMessage]:
        return await self.messages.list_for_session(session_id, before=before, limit=limit)

    async def staff_message(self, session_id: uuid.UUID, user: User, content: str) -> ChatMessage:
        chat = await self.get(session_id)
        if chat.status == ChatStatus.CLOSED:
            raise ConflictError("This chat is closed", code="chat_closed")
        if chat.assigned_to_id is None:
            # Replying to an unassigned chat claims it.
            chat.assigned_to_id = user.id
            chat.status = ChatStatus.ACTIVE
        elif chat.assigned_to_id != user.id and not has_permission(
            user.role, Permission.CHAT_MANAGE
        ):
            raise ForbiddenError("This chat is assigned to another staff member")
        chat.status = ChatStatus.ACTIVE
        return await self.add_message(
            chat, ChatSenderType.STAFF, content, sender_user_id=user.id, sender_name=user.full_name
        )

    async def assign(
        self, session_id: uuid.UUID, actor: User, assignee_id: uuid.UUID | None
    ) -> ChatSession:
        chat = await self.get(session_id)
        target_id = assignee_id or actor.id
        if target_id != actor.id and not has_permission(actor.role, Permission.CHAT_MANAGE):
            raise ForbiddenError("You can only assign chats to yourself")
        if (
            chat.assigned_to_id
            and chat.assigned_to_id != target_id
            and not has_permission(actor.role, Permission.CHAT_MANAGE)
        ):
            raise ForbiddenError("This chat is already assigned to someone else")
        assignee = await UserRepository(self.session).get(target_id)
        if assignee is None or assignee.status != UserStatus.ACTIVE:
            raise NotFoundError("Assignee not found or inactive")
        if not has_permission(assignee.role, Permission.CHAT_RESPOND):
            raise ForbiddenError("Assignee is not allowed to respond to chats")
        chat.assigned_to_id = assignee.id
        if chat.status != ChatStatus.CLOSED:
            chat.status = ChatStatus.ACTIVE
        await self.session.commit()
        await self.session.refresh(chat)
        await self.add_message(
            chat, ChatSenderType.SYSTEM, f"{assignee.full_name} joined the chat."
        )
        return chat

    async def close(self, session_id: uuid.UUID, actor: User) -> ChatSession:
        chat = await self.get(session_id)
        if chat.assigned_to_id not in (None, actor.id) and not has_permission(
            actor.role, Permission.CHAT_MANAGE
        ):
            raise ForbiddenError(
                "Only the assigned staff member or a supervisor can close this chat"
            )
        if chat.status != ChatStatus.CLOSED:
            chat.status = ChatStatus.CLOSED
            chat.closed_at = datetime.now(UTC)
            await self.session.commit()
            await self.add_message(chat, ChatSenderType.SYSTEM, "Chat closed by staff.")
        return chat

    async def stats(self, user: User) -> ChatStats:
        counts = await self.sessions.count_by_status()
        return ChatStats(
            waiting=counts.get("waiting", 0),
            active=counts.get("active", 0),
            closed_today=await self.sessions.count_closed_since(_today_start()),
            mine=await self.sessions.count_assigned(user.id),
        )

    # ------------------------------------------------------------------- agents
    async def agent_message(
        self, session_id: uuid.UUID, content: str, sender_name: str | None
    ) -> ChatMessage:
        chat = await self.get(session_id)
        if chat.status == ChatStatus.CLOSED:
            raise ConflictError("This chat is closed", code="chat_closed")
        chat.handled_by = HandledBy.AI
        return await self.add_message(chat, ChatSenderType.AGENT, content, sender_name=sender_name)

    # ------------------------------------------------------------------ helpers
    async def add_message(
        self,
        chat: ChatSession,
        sender_type: ChatSenderType,
        content: str,
        *,
        sender_user_id: uuid.UUID | None = None,
        sender_name: str | None = None,
    ) -> ChatMessage:
        message = ChatMessage(
            session_id=chat.id,
            sender_type=sender_type,
            sender_user_id=sender_user_id,
            sender_name=sender_name,
            content=content,
        )
        await self.messages.add(message)
        chat.last_message_at = message.created_at
        if sender_type != ChatSenderType.SYSTEM:
            chat.last_message_preview = content[:200]
        await self.session.commit()
        await self.session.refresh(chat)
        await self.events.publish(
            "chat.message.created", ChatMessageRead.model_validate(message).model_dump(mode="json")
        )
        await self._publish_updated(chat)
        return message

    async def _publish_updated(self, chat: ChatSession) -> None:
        # Staff get the full session; the visitor's channel only the status
        # (the full payload names the assigned staff member and their email).
        await self.events.publish("chat.session.updated", self._session_event(chat))
        await self.events.publish(
            "chat.session.status", {"session_id": str(chat.id), "status": str(chat.status)}
        )

    @staticmethod
    def _session_event(chat: ChatSession) -> dict[str, object]:
        data = ChatSessionRead.model_validate(chat).model_dump(mode="json")
        data["session_id"] = data["id"]
        return data
