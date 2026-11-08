"""/api/v1/auth — login, refresh, logout, me, change-password. Forked from Skuware auth_service,
Redis-free, impersonation-free.

`login` takes `{username, password}`, where `username` is the username or the account's email
(D-05, Phase 5.1): the body, the response, the rate limits and the error codes are unchanged.

`me` and every `LoginResponse` show the caller their own email (`self_view`, D-04).

`me` and `change_password` use `get_current_user_allow_pending`, so a user who still has to set
their own password can reach them (D-14). `login`, `refresh` and `logout` take no user dependency.

Refresh JWTs are single-use and logout denylists the presented one (WR-02, ADR 0012).
"""

from __future__ import annotations

import uuid

import jwt
from fastapi import APIRouter, Cookie, Depends, Request, Response
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.db import get_db
from ...core.deps import get_current_user_allow_pending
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
from ...schemas.auth import self_view
from ...services import auth_service, user_service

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


def _login_global_key() -> str:
    """One bucket for every client (slowapi passes no request to a key function without one)."""
    return "login-global"


@router.post("/login", response_model=LoginResponse)
@limiter.limit(settings.LOGIN_RATE_LIMIT)
# WR-09: all clients together, so many addresses cannot keep Argon2 (64 MiB each) busy. Read per
# request, so tests can lower it.
@limiter.limit(lambda: settings.LOGIN_GLOBAL_RATE_LIMIT, key_func=_login_global_key)
async def login(
    request: Request,
    response: Response,
    data: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    # The identifier is a username or an email (D-05), both matched case-insensitively (D-19).
    # One containing `@` is tried as an email first, then as a username, so a legacy username
    # with `@` still signs in. Either way exactly one Argon2 verify follows (a dummy one for an
    # unknown identifier), so the response does not reveal which lookup found the account.
    ident = data.username
    user = await user_service.get_user_by_email_ci(db, ident) if "@" in ident else None
    if user is None:
        user = await user_service.get_user_by_username_ci(db, ident)
    # WR-09: end the read before Argon2. Under BEGIN IMMEDIATE the session holds the SQLite write
    # lock for its whole transaction. commit, not rollback: expire_on_commit=False keeps `user`
    # loaded, while a rollback would expire it.
    await db.commit()
    # Raises invalid_credentials / account_deactivated.
    user = await auth_service.check_credentials(user, data.password)

    access, _, access_ttl = create_access_token(
        user.id, user.username, user.name, user.token_version
    )
    refresh, _, _ = create_refresh_token(user.id, user.username, user.name, user.token_version)
    _set_refresh_cookie(response, refresh)

    return LoginResponse(
        access_token=access,
        expires_in=access_ttl,
        user=self_view(user),
    )


@router.post("/refresh", response_model=RefreshResponse)
async def refresh(
    response: Response,
    db: AsyncSession = Depends(get_db),
    refresh_token: str | None = Cookie(None, alias=settings.REFRESH_TOKEN_COOKIE_NAME),
) -> RefreshResponse:
    """Spend the refresh cookie and issue a new access AND refresh JWT. The old refresh JWT is
    denylisted with its successor's jti. Reusing it after the grace window revokes every session
    of the user only if that successor has been used too; otherwise only this browser must sign
    in again (WR-02, WR-31)."""
    if not refresh_token:
        raise AuthenticationError("not_authenticated", "Missing refresh token.")
    try:
        payload = decode_token(refresh_token)
    except jwt.PyJWTError as exc:
        raise AuthenticationError("invalid_token", "Invalid refresh token.") from exc
    try:
        grant = await auth_service.spend_refresh_token(db, payload, successor_jti=str(uuid.uuid4()))
    except auth_service.RefreshRefusedAfterWriteError:
        await db.commit()  # keep the token_version bump / the cancelled successor
        raise
    await db.commit()
    user = grant.user

    access, _, access_ttl = create_access_token(
        user.id, user.username, user.name, user.token_version
    )
    new_refresh, _, _ = create_refresh_token(
        user.id, user.username, user.name, user.token_version, jti=grant.jti
    )
    _set_refresh_cookie(response, new_refresh)

    return RefreshResponse(access_token=access, expires_in=access_ttl)


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Clear the cookie and denylist the refresh JWT it held, so a copy of it stops working.
    Other devices keep their sessions."""
    # Read from the request, not a `Cookie()` parameter: the browser sends it by itself, and a
    # declared parameter would change the generated client's `logout()` signature.
    raw = request.cookies.get(settings.REFRESH_TOKEN_COOKIE_NAME)
    await auth_service.revoke_refresh_token(db, raw)
    await db.commit()
    _clear_refresh_cookie(response)
    return {"message": "Logged out"}


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user_allow_pending)) -> UserResponse:
    return self_view(current_user)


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
    Returns a fresh access token and rotates the refresh cookie. If a lead reset, another password
    change or a deactivation lands while the new password is hashed, nothing is written and the
    answer is 401 `session_revoked` (or `account_deactivated`)."""
    # WR-32: end the auth lookup's transaction (and with it the BEGIN IMMEDIATE write lock) before
    # the three Argon2 runs. commit, not rollback: expire_on_commit=False keeps `current_user`
    # loaded, while a rollback would expire it.
    await db.commit()
    prepared = await user_service.prepare_password_change(
        user=current_user,
        current_password=data.current_password,
        new_password=data.new_password,
    )
    user = await user_service.apply_password_change(db, prepared)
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
        user=self_view(user),
    )
