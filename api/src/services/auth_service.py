"""Credential check for `POST /auth/login` (D-19, CONCERNS "login timing").

- Usernames are matched case-insensitively and trimmed, through `get_user_by_username_ci`.
- An unknown username still runs one Argon2 verify (against a dummy hash), so response time does
  not reveal whether an account exists. Unknown user and wrong password share one error code.
- `account_deactivated` is returned only after a correct password, so it leaks nothing to someone
  who does not already know the password.
"""

from __future__ import annotations

import secrets
from functools import cache

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import AuthenticationError
from ..core.security import hash_password, verify_password
from ..models import User
from .user_service import get_user_by_username_ci

_INVALID = "Invalid username or password"


@cache
def _dummy_hash() -> str:
    """An Argon2 hash of a random secret nobody knows, built once per process."""
    return hash_password(secrets.token_urlsafe(16))


async def authenticate_user(db: AsyncSession, username: str, password: str) -> User:
    """Return the user for valid credentials, else raise AuthenticationError."""
    user = await get_user_by_username_ci(db, username)
    if user is None:
        verify_password(password, _dummy_hash())
        raise AuthenticationError("invalid_credentials", _INVALID)
    if not verify_password(password, user.password_hash):
        raise AuthenticationError("invalid_credentials", _INVALID)
    if not user.is_active:
        raise AuthenticationError("account_deactivated", "Your account is deactivated.")
    return user
