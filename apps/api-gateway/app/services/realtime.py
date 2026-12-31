"""Issues Centrifugo connection and subscription tokens after RBAC checks."""

from __future__ import annotations

from frontdesk_db.models import User

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError
from app.core.permissions import has_permission
from app.integrations.centrifugo import CentrifugoClient, get_centrifugo
from app.realtime.channels import chat_session, required_permission
from app.schemas.chat import RealtimeCredentials
from app.schemas.misc import RealtimeTokenResponse, SubscriptionTokenResponse


class RealtimeService:
    def __init__(self, client: CentrifugoClient | None = None) -> None:
        self.client = client or get_centrifugo()
        self.settings = get_settings()

    def connection_token(self, user: User) -> RealtimeTokenResponse:
        token = self.client.connection_token(
            str(user.id), info={"name": user.full_name, "role": user.role.value}
        )
        return RealtimeTokenResponse(
            url=self.settings.centrifugo_public_url,
            token=token,
            expires_in=self.settings.realtime_token_ttl_seconds,
        )

    def subscription_token(self, user: User, channel: str) -> SubscriptionTokenResponse:
        required = required_permission(channel, str(user.id))
        if required is False or (required is not None and not has_permission(user.role, required)):
            raise ForbiddenError("You may not subscribe to this channel", code="channel_forbidden")
        return SubscriptionTokenResponse(
            channel=channel,
            token=self.client.subscription_token(str(user.id), channel),
            expires_in=self.settings.realtime_token_ttl_seconds,
        )

    def visitor_credentials(self, session_id: str) -> RealtimeCredentials:
        """Anonymous visitors get a token limited to their own chat channel."""
        subject = f"visitor:{session_id}"
        channel = chat_session(session_id)
        return RealtimeCredentials(
            url=self.settings.centrifugo_public_url,
            token=self.client.connection_token(subject, info={"visitor": True}),
            channel=channel,
            subscription_token=self.client.subscription_token(subject, channel),
            expires_in=self.settings.realtime_token_ttl_seconds,
        )
