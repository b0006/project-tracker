"""Credential check for `POST /auth/login` (D-19, CONCERNS "login timing"), and the refresh-JWT
denylist behind `/auth/refresh` and `/auth/logout` (WR-02, ADR 0012).

- Usernames are matched case-insensitively and trimmed, through `get_user_by_username_ci`.
- An unknown username still runs one Argon2 verify (against a dummy hash), so response time does
  not reveal whether an account exists. Unknown user and wrong password share one error code.
- `account_deactivated` is returned only after a correct password, so it leaks nothing to someone
  who does not already know the password.
- A refresh JWT is single-use: `/auth/refresh` spends it (denylists its `jti`) and issues a new one.
  The same JWT presented again within `REFRESH_REUSE_GRACE` is a race between tabs sharing the
  cookie and is honoured; later it is treated as theft, and `token_version` is bumped so every
  session of that user dies (the thief's included). `/auth/logout` denylists the presented JWT.
"""

from __future__ import annotations

import asyncio
import secrets
from datetime import UTC, datetime, timedelta
from functools import cache

import jwt
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.deps import check_session
from ..core.errors import AuthenticationError
from ..core.security import TokenPayload, decode_token, hash_password, verify_password
from ..models import RevokedRefreshToken, User
from .user_service import get_user_by_username_ci

_INVALID = "Invalid username or password"


@cache
def _dummy_hash() -> str:
    """An Argon2 hash of a random secret nobody knows, built once per process."""
    return hash_password(secrets.token_urlsafe(16))


async def check_credentials(user: User | None, password: str) -> User:
    """The credential check for a user already looked up (or None). Touches no DB.

    Argon2id (64 MiB, t=3) runs in a worker thread (WR-09): on the event loop it would stall every
    request and MCP call for its whole duration."""
    if user is None:
        await asyncio.to_thread(lambda: verify_password(password, _dummy_hash()))
        raise AuthenticationError("invalid_credentials", _INVALID)
    if not await asyncio.to_thread(verify_password, password, user.password_hash):
        raise AuthenticationError("invalid_credentials", _INVALID)
    if not user.is_active:
        raise AuthenticationError("account_deactivated", "Your account is deactivated.")
    return user


async def authenticate_user(db: AsyncSession, username: str, password: str) -> User:
    """Return the user for valid credentials, else raise AuthenticationError.

    `POST /auth/login` does not call this: it ends the lookup's transaction (and with it the
    BEGIN IMMEDIATE write lock) before `check_credentials`, which a service may not do."""
    return await check_credentials(await get_user_by_username_ci(db, username), password)


# ── Refresh-JWT denylist (WR-02) ─────────────────────────────────────────────

# Two tabs share one refresh cookie and may refresh at the same moment; the loser presents the JWT
# the winner just spent. Inside this window that is not theft.
REFRESH_REUSE_GRACE = timedelta(seconds=30)

_REVOKED = "Your session was revoked. Log in again."


def utcnow() -> datetime:
    """Clock for the denylist. Tests monkeypatch it."""
    return datetime.now(UTC)


class RefreshTokenReusedError(AuthenticationError):
    """A spent refresh JWT came back after the grace window. `token_version` has been bumped and
    flushed: the adapter must COMMIT before re-raising, or the revocation is rolled back."""

    code = "session_revoked"
    detail = _REVOKED


async def _deny(db: AsyncSession, payload: TokenPayload, user_id: int, reason: str) -> None:
    now = utcnow()
    # Rows past their JWT's expiry protect nothing; keep the table at a few rows per user.
    await db.execute(delete(RevokedRefreshToken).where(RevokedRefreshToken.expires_at < now))
    db.add(
        RevokedRefreshToken(
            jti=payload.jti,
            user_id=user_id,
            reason=reason,
            revoked_at=now,
            expires_at=payload.exp,
        )
    )
    await db.flush()


async def spend_refresh_token(db: AsyncSession, payload: TokenPayload) -> User:
    """Validate a decoded refresh JWT for `/auth/refresh` and spend it. Returns the user to issue
    new tokens for. Raises `AuthenticationError` (or `RefreshTokenReusedError`, see there)."""
    if payload.typ != "refresh" or not payload.jti:
        raise AuthenticationError("invalid_token", "Invalid refresh token.")
    # Same check as the access path: a stolen refresh cookie dies with a reset (Pitfall 4).
    user = check_session(await db.get(User, payload.sub), payload.tv)

    row = await db.get(RevokedRefreshToken, payload.jti)
    if row is None:
        await _deny(db, payload, user.id, "rotated")
        return user
    if row.reason == "rotated":
        if utcnow() - row.revoked_at <= REFRESH_REUSE_GRACE:
            return user
        user.token_version = (user.token_version or 0) + 1
        await db.flush()
        raise RefreshTokenReusedError()
    raise AuthenticationError("session_revoked", _REVOKED)


async def revoke_refresh_token(db: AsyncSession, raw: str | None) -> None:
    """`/auth/logout`: denylist the presented refresh JWT so a copy of the cookie stops working.
    Best effort: a missing, expired, forged or foreign token is simply ignored."""
    if not raw:
        return
    try:
        payload = decode_token(raw)
    except jwt.PyJWTError:
        return
    if payload.typ != "refresh" or not payload.jti:
        return
    if await db.get(User, payload.sub) is None:
        return
    row = await db.get(RevokedRefreshToken, payload.jti)
    if row is None:
        await _deny(db, payload, payload.sub, "logout")
    elif row.reason != "logout":
        # A spent JWT that is still inside the grace window must not be honoured after logout.
        row.reason = "logout"
        await db.flush()
