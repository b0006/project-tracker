"""FastAPI dependencies. Forked from Skuware `wms_service/src/core/deps.py`, stripped of sub_tenant.

Both dependencies accept EITHER a JWT access token OR a long-lived `skut_` API token, and both
resolve to the same User row.

- `get_current_user` is the default for every router. It refuses a user who still has to set
  their own password (403 `password_change_required`, D-14), so a new route is safe by default.
- `get_current_user_allow_pending` skips that gate. Use it ONLY for `GET /auth/me` and
  `POST /auth/change-password`.

Every JWT (access here, refresh in `/auth/refresh`) goes through `check_session`: the `tv` claim
must equal `users.token_version` (D-16). A password change, a lead's reset or a deactivation bumps
the version, so every older JWT of that user stops working on its next request.

The fresh-link window (Phase 5.1, D-10, D-24): `get_link_auth_time` reads `amr` and `auth_time`
from the request's validated access JWT, and `link_window_open` says whether that link sign-in is
less than `LINK_WINDOW` old. Inside it, `POST /auth/change-password` and an own email change on
`PATCH /users/{id}` need no current password. The window is server-authoritative and independent
of anything the UI shows: only an access JWT minted by spending a sign-in link carries the claims,
refreshed access JWTs never do, and `skut_` API tokens never open it. `check_session` ignores
`amr`, so every session rule above is unchanged.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ApiToken, User
from .db import get_db
from .errors import AuthenticationError, PasswordChangeRequiredError
from .security import decode_token, hash_api_token

# auto_error=False: a missing header reaches _authenticate, which raises our own 401 code.
_bearer = HTTPBearer(auto_error=False)

_INVALID_TOKEN = "Your session is not valid. Sign in again."

# D-18: write api_tokens.last_used_at at most once per interval per token (REST and MCP alike),
# so a chatty MCP client does not turn every read into a write.
TOKEN_TOUCH_INTERVAL = timedelta(minutes=5)

# D-10: how long after a link sign-in the current password may be skipped.
LINK_WINDOW = timedelta(minutes=15)


def utcnow() -> datetime:
    """Clock for the token-touch throttle. Tests monkeypatch it."""
    return datetime.now(UTC)


def touch_api_token(row: ApiToken, now: datetime) -> bool:
    """Set `last_used_at` if it is unset or older than TOKEN_TOUCH_INTERVAL. Returns True when it
    changed, so the caller knows to commit. `last_used_at` is UTCDateTime, so it is always aware."""
    last = row.last_used_at
    if last is not None and now - last < TOKEN_TOUCH_INTERVAL:
        return False
    row.last_used_at = now
    return True


def check_session(user: User | None, token_version: int) -> User:
    """Shared session check for access and refresh JWTs (D-16, Pitfall 4).

    Order matters: a deactivated user sees `account_deactivated` even though deactivation also
    bumped their token version. The built-in GitHub account (D-18) never holds a session: a JWT
    for it is refused like a deactivated account's (defence in depth; it cannot log in)."""
    if user is None:
        raise AuthenticationError("invalid_token", _INVALID_TOKEN)
    if not user.is_active or user.is_system:
        raise AuthenticationError("account_deactivated", "This account has been deactivated.")
    if (user.token_version or 0) != token_version:
        raise AuthenticationError("session_revoked", "Your session was revoked. Log in again.")
    return user


async def _resolve_api_token(
    db: AsyncSession, hashed: str, *, fresh: bool = False
) -> tuple[ApiToken, User]:
    """The live API token with this hash and its active owner, or a 401.

    `fresh=True` re-SELECTs both rows and overwrites what the identity map holds
    (`populate_existing`). Use it after a commit: `expire_on_commit=False` keeps the old values,
    and `db.get` would hand them back without asking the DB."""
    opts = {"populate_existing": True} if fresh else {}
    api_token = (
        await db.execute(
            select(ApiToken)
            .where(ApiToken.token_hash == hashed, ApiToken.revoked_at.is_(None))
            .execution_options(**opts)
        )
    ).scalar_one_or_none()
    if not api_token:
        raise AuthenticationError("invalid_token", "Invalid or revoked API token.")
    user = await db.get(User, api_token.user_id, populate_existing=fresh)
    if not user:
        raise AuthenticationError("invalid_token", "Invalid or revoked API token.")
    # D-18: the built-in GitHub account never holds an API token; refused like a deactivated one.
    if not user.is_active or user.is_system:
        raise AuthenticationError("account_deactivated", "This account has been deactivated.")
    return api_token, user


async def _authenticate(db: AsyncSession, creds: HTTPAuthorizationCredentials | None) -> User:
    if creds is None or not creds.credentials.strip():
        raise AuthenticationError("not_authenticated", "Not authenticated.")
    raw = creds.credentials.strip()

    # 1) API token (prefix-matched so random strings are not decoded as JWTs)
    if raw.startswith("skut_"):
        hashed = hash_api_token(raw)
        api_token, user = await _resolve_api_token(db, hashed)
        if touch_api_token(api_token, utcnow()):
            # Commit now: a GET route never commits, and the touch would be rolled back with it.
            await db.commit()
            # WR-01: the commit ended the transaction those rows were read in. The handler runs
            # in a new one, so re-read the token and its owner there: a role change, deactivation,
            # reset or revocation that landed in between must be what `require_lead`,
            # the forced-change gate and the password checks see.
            api_token, user = await _resolve_api_token(db, hashed, fresh=True)
        return user

    # 2) JWT access token
    try:
        payload = decode_token(raw)
    except jwt.PyJWTError as exc:
        raise AuthenticationError("invalid_token", _INVALID_TOKEN) from exc
    if payload.typ != "access":
        raise AuthenticationError("invalid_token", _INVALID_TOKEN)
    return check_session(await db.get(User, payload.sub), payload.tv)


async def get_current_user_allow_pending(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    return await _authenticate(db, creds)


async def get_current_user(user: User = Depends(get_current_user_allow_pending)) -> User:
    if user.must_change_password:
        raise PasswordChangeRequiredError()
    return user


async def get_link_auth_time(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> datetime | None:
    """The `auth_time` of the caller's link sign-in, or None (D-10).

    None for no credentials, a `skut_` API token, a token that does not decode, a non-access
    token, or any `amr` other than the string "link". Authentication itself stays with the route's
    user dependency; this only reads claims of the same bearer (FastAPI resolves `_bearer` once
    per request)."""
    if creds is None:
        return None
    raw = creds.credentials.strip()
    if not raw or raw.startswith("skut_"):
        return None
    try:
        payload = decode_token(raw)
    except jwt.PyJWTError:
        return None
    if payload.typ != "access" or payload.amr != "link":
        return None
    return payload.auth_time


def link_window_open(auth_time: datetime | None, now: datetime) -> bool:
    """True while a link sign-in at `auth_time` is less than `LINK_WINDOW` old. A future
    `auth_time` (clock skew or a forged claim) never opens it."""
    return auth_time is not None and timedelta(0) <= now - auth_time < LINK_WINDOW
