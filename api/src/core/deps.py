"""FastAPI dependencies. Forked from Skuware `wms_service/src/core/deps.py`, stripped of sub_tenant.

Both dependencies accept EITHER a JWT access token OR a long-lived `skut_` API token, and both
resolve to the same User row.

- `get_current_user` is the default for every router. It refuses a user who still has to set
  their own password (403 `password_change_required`, D-14), so a new route is safe by default.
- `get_current_user_allow_pending` skips that gate. Use it ONLY for `GET /auth/me` and
  `POST /auth/change-password`.
"""

from __future__ import annotations

from datetime import UTC, datetime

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


async def _authenticate(db: AsyncSession, creds: HTTPAuthorizationCredentials | None) -> User:
    if creds is None or not creds.credentials.strip():
        raise AuthenticationError("not_authenticated", "Not authenticated.")
    raw = creds.credentials.strip()

    # 1) API token (prefix-matched so random strings are not decoded as JWTs)
    if raw.startswith("skut_"):
        hashed = hash_api_token(raw)
        result = await db.execute(
            select(ApiToken).where(ApiToken.token_hash == hashed, ApiToken.revoked_at.is_(None))
        )
        api_token = result.scalar_one_or_none()
        if not api_token:
            raise AuthenticationError("invalid_token", "Invalid or revoked API token.")
        user = await db.get(User, api_token.user_id)
        if not user:
            raise AuthenticationError("invalid_token", "Invalid or revoked API token.")
        if not user.is_active:
            raise AuthenticationError("account_deactivated", "This account has been deactivated.")
        # last_used_at is a cheap write-through; don't flush in the request path if it becomes hot.
        api_token.last_used_at = datetime.now(UTC)
        await db.flush()
        return user

    # 2) JWT access token
    try:
        payload = decode_token(raw)
    except jwt.PyJWTError as exc:
        raise AuthenticationError("invalid_token", _INVALID_TOKEN) from exc
    if payload.typ != "access":
        raise AuthenticationError("invalid_token", _INVALID_TOKEN)
    user = await db.get(User, payload.sub)
    if not user:
        raise AuthenticationError("invalid_token", _INVALID_TOKEN)
    if not user.is_active:
        raise AuthenticationError("account_deactivated", "This account has been deactivated.")
    return user


async def get_current_user_allow_pending(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    return await _authenticate(db, creds)


async def get_current_user(user: User = Depends(get_current_user_allow_pending)) -> User:
    if user.must_change_password:
        raise PasswordChangeRequiredError()
    return user
