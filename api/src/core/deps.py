"""FastAPI dependencies. Forked from Skuware `wms_service/src/core/deps.py`, stripped of sub_tenant.

`get_current_user` accepts EITHER a JWT access token OR a long-lived API token.
Both resolve to the same User row.
"""
from __future__ import annotations

from typing import Optional

import jwt
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ApiToken, User
from .db import get_db
from .security import decode_token, hash_api_token


class AuthError(HTTPException):
    def __init__(self, detail: str = "Not authenticated"):
        super().__init__(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


async def _resolve_user(
    db: AsyncSession,
    raw: str,
) -> User:
    # 1) Try as an API token (we prefix-match to avoid decoding every random string as JWT)
    if raw.startswith("skut_"):
        hashed = hash_api_token(raw)
        result = await db.execute(
            select(ApiToken).where(ApiToken.token_hash == hashed, ApiToken.revoked_at.is_(None))
        )
        api_token = result.scalar_one_or_none()
        if not api_token:
            raise AuthError("Invalid or revoked API token")
        user = await db.get(User, api_token.user_id)
        if not user or not user.is_active:
            raise AuthError("User is inactive")
        # last_used_at is a cheap write-through; don't flush in the request path if it becomes hot.
        from datetime import datetime, timezone
        api_token.last_used_at = datetime.now(timezone.utc)
        await db.flush()
        return user

    # 2) Otherwise, try as a JWT access token
    try:
        payload = decode_token(raw)
    except jwt.PyJWTError as exc:  # noqa: BLE001 — PyJWTError covers all decode failures
        raise AuthError(f"Invalid token: {exc}") from exc
    if payload.typ != "access":
        raise AuthError("Wrong token type (expected access)")
    user = await db.get(User, payload.sub)
    if not user or not user.is_active:
        raise AuthError("User is inactive")
    return user


async def get_current_user(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthError("Authorization header required")
    raw = authorization.split(" ", 1)[1].strip()
    if not raw:
        raise AuthError("Empty token")
    return await _resolve_user(db, raw)
