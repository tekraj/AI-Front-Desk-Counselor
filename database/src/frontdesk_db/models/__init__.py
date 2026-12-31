"""ORM models. Import everything here so Alembic autogenerate sees all tables."""

from frontdesk_db.models.call import Call, CallTranscriptSegment
from frontdesk_db.models.chat import ChatMessage, ChatSession
from frontdesk_db.models.document import Document
from frontdesk_db.models.sip_device import SipDevice
from frontdesk_db.models.user import User

__all__ = [
    "Call",
    "CallTranscriptSegment",
    "ChatMessage",
    "ChatSession",
    "Document",
    "SipDevice",
    "User",
]
