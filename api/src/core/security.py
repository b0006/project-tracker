"""JWT + password hashing. Forked from Skuware `services/shared/shared/auth/`, stripped.

Uses Argon2id (same as Skuware) — avoids the passlib/bcrypt 4.x breakage.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from .config import settings

_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)


# --------------------------------------------------------------------
# Password hashing
# --------------------------------------------------------------------


def hash_password(plain: str) -> str:
    return _hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        _hasher.verify(hashed, plain)
        return True
    except (VerifyMismatchError, InvalidHashError):
        return False


# Temporary passwords (D-10): 16 characters, no look-alikes (0 O 1 l I), ~92 bits.
TEMP_PASSWORD_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"


def generate_temp_password(length: int = 16) -> str:
    return "".join(secrets.choice(TEMP_PASSWORD_ALPHABET) for _ in range(length))


# --------------------------------------------------------------------
# JWT access + refresh
# --------------------------------------------------------------------


@dataclass
class TokenPayload:
    jti: str
    sub: int  # user_id
    typ: str  # "access" or "refresh"
    username: str
    name: str
    exp: datetime
    iat: datetime


def _encode(
    sub: int,
    username: str,
    name: str,
    typ: str,
    expires_delta: timedelta,
    jti: str | None = None,
) -> tuple[str, str]:
    now = datetime.now(UTC)
    token_jti = jti or str(uuid.uuid4())
    payload = {
        "jti": token_jti,
        "sub": str(sub),
        "typ": typ,
        "username": username,
        "name": name,
        "iat": now,
        "exp": now + expires_delta,
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return token, token_jti


def create_access_token(user_id: int, username: str, name: str) -> tuple[str, str, int]:
    """Return (token, jti, expires_in_seconds)."""
    delta = timedelta(hours=settings.JWT_ACCESS_TOKEN_EXPIRE_HOURS)
    token, jti = _encode(user_id, username, name, "access", delta)
    return token, jti, int(delta.total_seconds())


def create_refresh_token(
    user_id: int, username: str, name: str, jti: str | None = None
) -> tuple[str, str, int]:
    """Return (token, jti, expires_in_seconds)."""
    delta = timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    token, jti_out = _encode(user_id, username, name, "refresh", delta, jti=jti)
    return token, jti_out, int(delta.total_seconds())


def decode_token(token: str) -> TokenPayload:
    """Decode + validate a JWT. Raises jwt.PyJWTError on any failure."""
    payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    return TokenPayload(
        jti=payload.get("jti", ""),
        sub=int(payload["sub"]),
        typ=payload.get("typ", "access"),
        username=payload.get("username", ""),
        name=payload.get("name", ""),
        iat=datetime.fromtimestamp(payload["iat"], tz=UTC),
        exp=datetime.fromtimestamp(payload["exp"], tz=UTC),
    )


# --------------------------------------------------------------------
# API tokens (long-lived, sha256-hashed, for Claude / CLI)
# --------------------------------------------------------------------

API_TOKEN_PREFIX = "skut_"  # so tokens are recognizable in logs + searchable in leaks


def generate_api_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hex). Raw token is shown ONCE to the user; hash is stored."""
    raw = API_TOKEN_PREFIX + secrets.token_urlsafe(32)
    hashed = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw, hashed


def hash_api_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
