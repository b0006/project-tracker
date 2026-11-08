"""Credential check for `POST /auth/login` (D-19, CONCERNS "login timing"), and the refresh-JWT
denylist behind `/auth/refresh` and `/auth/logout` (WR-02, ADR 0012).

- Usernames are matched case-insensitively and trimmed, through `get_user_by_username_ci`.
- An unknown username still runs one Argon2 verify (against a dummy hash), so response time does
  not reveal whether an account exists. Unknown user and wrong password share one error code.
- `account_deactivated` is returned only after a correct password, so it leaks nothing to someone
  who does not already know the password.
- The built-in GitHub account (`is_system`, D-18) never signs in: it is handled as an unknown user.
- A refresh JWT is single-use: `/auth/refresh` spends it (denylists its `jti`, recording the
  successor's) and issues a new one. The same JWT presented again within `REFRESH_REUSE_GRACE` is
  a race between tabs sharing the cookie and is honoured on the same chain. Later it is theft only
  if the successor has been used too (two holders): `token_version` is bumped so every session of
  that user dies, the thief's included. If the successor was never used, the refresh response was
  most likely lost: the successor is cancelled and only this browser signs in again (WR-31).
  `/auth/logout` denylists the presented JWT.
"""

from __future__ import annotations

import asyncio
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cache

import jwt
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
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
    request and MCP call for its whole duration.

    The built-in GitHub account (D-18) is treated exactly like a missing user: the same dummy-hash
    verify (so timing matches) and the same `invalid_credentials`, whatever the password."""
    if user is None or user.is_system:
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


# ── Refresh-JWT denylist (WR-02, WR-31) ──────────────────────────────────────

# Two tabs share one refresh cookie and may refresh at the same moment; the loser presents the JWT
# the winner just spent. Inside this window that is not theft.
REFRESH_REUSE_GRACE = timedelta(seconds=30)
# Copies of one successor jti issued inside the grace window carry slightly later `exp` values than
# the copy whose row is written first; keep rows a little past their `exp` so none outlives its row.
_PRUNE_MARGIN = REFRESH_REUSE_GRACE * 2

_REVOKED = "Your session was revoked. Log in again."


def utcnow() -> datetime:
    """Clock for the denylist. Tests monkeypatch it."""
    return datetime.now(UTC)


class RefreshRefusedAfterWriteError(AuthenticationError):
    """A refusal that has already flushed a denylist or `token_version` change. The adapter must
    COMMIT before re-raising, or the change is rolled back with the request."""


class RefreshTokenReusedError(RefreshRefusedAfterWriteError):
    """A spent refresh JWT came back after the grace window AND its successor has been used: two
    holders, so theft. `token_version` has been bumped, ending every session of the user."""

    code = "session_revoked"
    detail = _REVOKED


class RefreshTokenSupersededError(RefreshRefusedAfterWriteError):
    """A spent refresh JWT came back after the grace window, but its successor was never used: the
    refresh response was lost (WR-31). Only this browser signs in again; the unused successor has
    been cancelled so nobody else can hold it."""

    code = "invalid_token"
    detail = "Your session has ended. Log in again."


@dataclass(frozen=True)
class RefreshGrant:
    """What `/auth/refresh` issues: tokens for `user`, the new refresh JWT carrying `jti`."""

    user: User
    jti: str


async def _deny(
    db: AsyncSession,
    *,
    jti: str,
    user_id: int,
    reason: str,
    expires_at: datetime,
    successor_jti: str | None = None,
) -> RevokedRefreshToken:
    now = utcnow()
    # Rows past their JWT's expiry protect nothing; keep the table at a few rows per user.
    await db.execute(
        delete(RevokedRefreshToken).where(RevokedRefreshToken.expires_at < now - _PRUNE_MARGIN)
    )
    row = RevokedRefreshToken(
        jti=jti,
        user_id=user_id,
        reason=reason,
        revoked_at=now,
        expires_at=expires_at,
        successor_jti=successor_jti,
    )
    db.add(row)
    await db.flush()
    return row


def _successor_expiry() -> datetime:
    """An upper bound for the `exp` of a successor issued before now (only its jti is stored)."""
    return utcnow() + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)


async def spend_refresh_token(
    db: AsyncSession, payload: TokenPayload, *, successor_jti: str
) -> RefreshGrant:
    """Validate a decoded refresh JWT for `/auth/refresh` and spend it.

    `successor_jti` is the jti the adapter will put in the new refresh JWT; it is recorded on the
    spent row so a later reuse can tell a lost response from a second holder (WR-31). Returns the
    user and the jti to issue, which is the existing successor's inside the grace window, so tabs
    racing on one cookie stay on a single chain (IN-32). Raises `AuthenticationError`, or a
    `RefreshRefusedAfterWriteError` the adapter must commit before re-raising."""
    if payload.typ != "refresh" or not payload.jti:
        raise AuthenticationError("invalid_token", "Invalid refresh token.")
    # Same check as the access path: a stolen refresh cookie dies with a reset (Pitfall 4).
    user = check_session(await db.get(User, payload.sub), payload.tv)

    row = await db.get(RevokedRefreshToken, payload.jti)
    if row is None:
        await _deny(
            db,
            jti=payload.jti,
            user_id=user.id,
            reason="rotated",
            expires_at=payload.exp,
            successor_jti=successor_jti,
        )
        return RefreshGrant(user, successor_jti)
    if row.reason != "rotated":
        raise AuthenticationError("session_revoked", _REVOKED)

    successor = await db.get(RevokedRefreshToken, row.successor_jti) if row.successor_jti else None
    if utcnow() - row.revoked_at <= REFRESH_REUSE_GRACE:
        if successor is not None and successor.reason != "rotated":
            # The chain was logged out (or cancelled) meanwhile; do not re-arm it.
            raise AuthenticationError("session_revoked", _REVOKED)
        if row.successor_jti is None:
            # A row spent before migration 0008: link it now, so the racing tabs share one chain.
            row.successor_jti = successor_jti
            await db.flush()
        return RefreshGrant(user, row.successor_jti)

    if successor is not None and successor.reason in ("rotated", "logout"):
        # Two holders: the successor has been presented, and now the spent JWT came back too.
        user.token_version = (user.token_version or 0) + 1
        await db.flush()
        raise RefreshTokenReusedError()
    if row.successor_jti and successor is None:
        # Nobody has used the successor: most likely the refresh response never arrived. Cancel
        # the successor, so a thief who spent this JWT first cannot keep it, and refuse only here.
        await _deny(
            db,
            jti=row.successor_jti,
            user_id=user.id,
            reason="superseded",
            expires_at=_successor_expiry(),
        )
    raise RefreshTokenSupersededError()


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
        await _deny(
            db, jti=payload.jti, user_id=payload.sub, reason="logout", expires_at=payload.exp
        )
        return
    if row.reason != "logout":
        # A spent JWT that is still inside the grace window must not be honoured after logout.
        row.reason = "logout"
        await db.flush()
    await _revoke_live_successor(db, row)


# A chain only grows one link per refresh; this bound just keeps a corrupt chain from looping.
_MAX_CHAIN = 32


async def _revoke_live_successor(db: AsyncSession, row: RevokedRefreshToken) -> None:
    """Logout presented a JWT that had already been spent (WR-33): a refresh raced the logout,
    rotated the cookie, and the browser may have kept the new one. Revoke the newest, still-valid
    refresh JWT of that chain too, so "Log out" really ends this session."""
    jti = row.successor_jti
    for _ in range(_MAX_CHAIN):
        if not jti:
            return
        link = await db.get(RevokedRefreshToken, jti)
        if link is None:
            await _deny(
                db, jti=jti, user_id=row.user_id, reason="logout", expires_at=_successor_expiry()
            )
            return
        if link.reason != "rotated":
            return  # already logged out or cancelled
        jti = link.successor_jti
