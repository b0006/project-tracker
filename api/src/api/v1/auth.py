"""/api/v1/auth — login, refresh, logout, me. Forked from Skuware auth_service, Redis-free, impersonation-free."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.db import get_db
from ...core.deps import AuthError, get_current_user
from ...core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
)
from ...models import User
from ...schemas import LoginRequest, LoginResponse, RefreshResponse, UserResponse
from ...services import authenticate_user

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
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    access, _, access_ttl = create_access_token(user.id, user.username, user.name)
    refresh, _, _ = create_refresh_token(user.id, user.username, user.name)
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
    refresh_token: Optional[str] = Cookie(None, alias=settings.REFRESH_TOKEN_COOKIE_NAME),
) -> RefreshResponse:
    if not refresh_token:
        raise AuthError("Missing refresh token")
    try:
        payload = decode_token(refresh_token)
    except jwt.PyJWTError as exc:
        raise AuthError(f"Invalid refresh token: {exc}") from exc
    if payload.typ != "refresh":
        raise AuthError("Wrong token type (expected refresh)")
    user = await db.get(User, payload.sub)
    if not user or not user.is_active:
        raise AuthError("User is inactive")

    # Rotate: issue new access AND new refresh (same identity, new exp)
    access, _, access_ttl = create_access_token(user.id, user.username, user.name)
    new_refresh, _, _ = create_refresh_token(user.id, user.username, user.name)
    _set_refresh_cookie(response, new_refresh)

    return RefreshResponse(access_token=access, expires_in=access_ttl)


@router.post("/logout")
async def logout(response: Response) -> dict:
    _clear_refresh_cookie(response)
    return {"message": "Logged out"}


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
