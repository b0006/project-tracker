"""/api/v1/auth — login, refresh, logout, me, change-password. Forked from Skuware auth_service,
Redis-free, impersonation-free.

`me` and `change_password` use `get_current_user_allow_pending`, so a user who still has to set
their own password can reach them (D-14). `login`, `refresh` and `logout` take no user dependency.
"""

from __future__ import annotations

import jwt
from fastapi import APIRouter, Cookie, Depends, Request, Response
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.db import get_db
from ...core.deps import check_session, get_current_user_allow_pending
from ...core.errors import AuthenticationError
from ...core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
)
from ...models import User
from ...schemas import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    RefreshResponse,
    UserResponse,
)
from ...services import authenticate_user, user_service

router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.REFRESH_TOKEN_COOKIE_NAME,
        value=token,
        max_age=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN or None,
        path="/",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.REFRESH_TOKEN_COOKIE_NAME,
        path="/",
        domain=settings.COOKIE_DOMAIN or None,
    )


@router.post("/login", response_model=LoginResponse)
@limiter.limit(settings.LOGIN_RATE_LIMIT)
async def login(
    request: Request,
    response: Response,
    data: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    user = await authenticate_user(db, data.username, data.password)
    if not user:
        raise AuthenticationError("invalid_credentials", "Invalid username or password.")

    access, _, access_ttl = create_access_token(
        user.id, user.username, user.name, user.token_version
    )
    refresh, _, _ = create_refresh_token(user.id, user.username, user.name, user.token_version)
    _set_refresh_cookie(response, refresh)

    return LoginResponse(
        access_token=access,
        expires_in=access_ttl,
        user=UserResponse.model_validate(user),
    )


@router.post("/refresh", response_model=RefreshResponse)
async def refresh(
    response: Response,
    db: AsyncSession = Depends(get_db),
    refresh_token: str | None = Cookie(None, alias=settings.REFRESH_TOKEN_COOKIE_NAME),
) -> RefreshResponse:
    if not refresh_token:
        raise AuthenticationError("not_authenticated", "Missing refresh token.")
    try:
        payload = decode_token(refresh_token)
    except jwt.PyJWTError as exc:
        raise AuthenticationError("invalid_token", "Invalid refresh token.") from exc
    if payload.typ != "refresh":
        raise AuthenticationError("invalid_token", "Invalid refresh token.")
    # Same check as the access path: a stolen refresh cookie dies with a reset (Pitfall 4).
    user = check_session(await db.get(User, payload.sub), payload.tv)

    # Rotate: issue new access AND new refresh (same identity, new exp)
    access, _, access_ttl = create_access_token(
        user.id, user.username, user.name, user.token_version
    )
    new_refresh, _, _ = create_refresh_token(user.id, user.username, user.name, user.token_version)
    _set_refresh_cookie(response, new_refresh)

    return RefreshResponse(access_token=access, expires_in=access_ttl)


@router.post("/logout")
async def logout(response: Response) -> dict:
    _clear_refresh_cookie(response)
    return {"message": "Logged out"}


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user_allow_pending)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.post("/change-password", response_model=LoginResponse)
@limiter.limit(settings.LOGIN_RATE_LIMIT)
async def change_password(
    request: Request,
    response: Response,
    data: ChangePasswordRequest,
    current_user: User = Depends(get_current_user_allow_pending),
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Change the caller's own password (D-12). A wrong current password is a 400
    `invalid_current_password`, never a 401, so the UI does not treat it as a dead session.
    Returns a fresh access token and rotates the refresh cookie."""
    user = await user_service.change_password(
        db,
        user=current_user,
        current_password=data.current_password,
        new_password=data.new_password,
    )
    await db.commit()
    await db.refresh(user)

    access, _, access_ttl = create_access_token(
        user.id, user.username, user.name, user.token_version
    )
    new_refresh, _, _ = create_refresh_token(user.id, user.username, user.name, user.token_version)
    _set_refresh_cookie(response, new_refresh)
    return LoginResponse(
        access_token=access,
        expires_in=access_ttl,
        user=UserResponse.model_validate(user),
    )
