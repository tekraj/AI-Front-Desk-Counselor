from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.schemas.misc import (
    RealtimeTokenResponse,
    SubscriptionTokenRequest,
    SubscriptionTokenResponse,
)
from app.services.realtime import RealtimeService

router = APIRouter(prefix="/realtime", tags=["realtime"])


@router.post("/token", response_model=RealtimeTokenResponse, summary="Centrifugo connection token")
async def connection_token(user: CurrentUser) -> RealtimeTokenResponse:
    return RealtimeService().connection_token(user)


@router.post(
    "/subscription-token",
    response_model=SubscriptionTokenResponse,
    summary="Centrifugo subscription token for a channel (RBAC-checked)",
)
async def subscription_token(
    body: SubscriptionTokenRequest, user: CurrentUser
) -> SubscriptionTokenResponse:
    return RealtimeService().subscription_token(user, body.channel)
