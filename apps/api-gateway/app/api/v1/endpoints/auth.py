from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response, status
from frontdesk_db.models import User

from app.api.deps import CurrentUser, DbSession, client_ip
from app.core.config import get_settings
from app.core.permissions import permissions_for
from app.core.rate_limit import enforce_rate_limit
from app.schemas.auth import ChangePasswordRequest, LoginRequest, TokenResponse
from app.schemas.common import MessageResponse
from app.schemas.user import CurrentUser as CurrentUserSchema
from app.services.auth import AuthService, IssuedTokens

router = APIRouter(prefix="/auth", tags=["auth"])


def _current_user_schema(user: User) -> CurrentUserSchema:
    data = CurrentUserSchema.model_validate(
        {**user.__dict__, "permissions": sorted(permissions_for(user.role))}
    )
    return data


def _set_refresh_cookie(response: Response, tokens: IssuedTokens) -> None:
    s = get_settings()
    response.set_cookie(
        key=s.refresh_cookie_name,
        value=tokens.refresh_token,
        httponly=True,
        secure=s.refresh_cookie_secure,
        samesite=s.refresh_cookie_samesite,
        domain=s.refresh_cookie_domain,
        path=f"{s.api_v1_prefix}/auth",
        expires=tokens.refresh_expires_at,
    )


def _token_response(response: Response, tokens: IssuedTokens) -> TokenResponse:
    _set_refresh_cookie(response, tokens)
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(
        access_token=tokens.access_token,
        expires_in=tokens.access_expires_in,
        user=_current_user_schema(tokens.user),
    )


@router.post("/login", response_model=TokenResponse, summary="Sign in with email and password")
async def login(
    body: LoginRequest, request: Request, response: Response, session: DbSession
) -> TokenResponse:
    ip = client_ip(request) or "unknown"
    await enforce_rate_limit(f"login:ip:{ip}", 20, 60)
    await enforce_rate_limit(f"login:email:{body.email.lower()}", 10, 300)
    tokens = await AuthService(session).authenticate(body.email, body.password, ip)
    return _token_response(response, tokens)


@router.post("/refresh", response_model=TokenResponse, summary="Rotate refresh token")
async def refresh(
    response: Response,
    session: DbSession,
    fd_refresh: Annotated[str | None, Cookie(alias="fd_refresh")] = None,
) -> TokenResponse:
    tokens = await AuthService(session).refresh(fd_refresh)
    return _token_response(response, tokens)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    response: Response,
    session: DbSession,
    fd_refresh: Annotated[str | None, Cookie(alias="fd_refresh")] = None,
) -> MessageResponse:
    s = get_settings()
    await AuthService(session).logout(fd_refresh)
    response.delete_cookie(
        s.refresh_cookie_name, path=f"{s.api_v1_prefix}/auth", domain=s.refresh_cookie_domain
    )
    return MessageResponse(message="Signed out")


@router.get("/me", response_model=CurrentUserSchema)
async def me(user: CurrentUser) -> CurrentUserSchema:
    return _current_user_schema(user)


@router.post("/change-password", response_model=MessageResponse, status_code=status.HTTP_200_OK)
async def change_password(
    body: ChangePasswordRequest, user: CurrentUser, session: DbSession
) -> MessageResponse:
    await AuthService(session).change_password(user, body.current_password, body.new_password)
    return MessageResponse(message="Password changed. Please sign in again.")
