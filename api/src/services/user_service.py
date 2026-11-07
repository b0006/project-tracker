"""Account lifecycle: create, self password change, profile edits, case-insensitive lookup.

Rules (D-06, D-08, D-10, D-12, D-13):
- authorization is checked here (`require_lead`), not only in the adapters;
- functions only `flush()`; the REST handler, MCP tool or CLI command owns `commit()`;
- a temporary password is returned once to the caller and never logged, stored in plaintext or
  attached to an activity event.
"""

from __future__ import annotations

import re

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import BadRequestError, ConflictError
from ..core.security import generate_temp_password, hash_password, verify_password
from ..models import User
from .authz import Actor, require_lead

# New and changed usernames only (D-19). Legacy names that do not match are kept as long as they
# are not edited.
USERNAME_NEW_RE = r"^[A-Za-z0-9._-]{2,32}$"
_USERNAME_NEW = re.compile(USERNAME_NEW_RE)

ROLES = ("lead", "member")
MIN_PASSWORD_LENGTH = 10

_USERNAME_TAKEN = "Username already taken, regardless of letter case."


def normalize_username(raw: str) -> str:
    return raw.strip()


def validate_new_username(raw: str) -> str:
    name = normalize_username(raw)
    if not _USERNAME_NEW.fullmatch(name):
        raise BadRequestError(
            "username_invalid",
            "Use 2–32 letters, numbers, dots, dashes or underscores.",  # noqa: RUF001 (UI copy)
        )
    return name


async def get_user_by_username_ci(
    db: AsyncSession, username: str, *, active_only: bool = False
) -> User | None:
    stmt = select(User).where(func.lower(User.username) == normalize_username(username).lower())
    if active_only:
        stmt = stmt.where(User.is_active.is_(True))
    return (await db.execute(stmt)).scalar_one_or_none()


def check_new_password(user: User, new_password: str) -> None:
    if len(new_password) < MIN_PASSWORD_LENGTH:
        raise BadRequestError("password_too_short", "Use at least 10 characters.")
    if new_password.casefold() == user.username.casefold():
        raise BadRequestError(
            "password_matches_username", "Your password can't be the same as your username."
        )
    if verify_password(new_password, user.password_hash):
        raise BadRequestError(
            "password_reused", "Choose a password different from your current one."
        )


async def create_user(
    db: AsyncSession, *, actor: Actor, username: str, name: str, role: str = "member"
) -> tuple[User, str]:
    """Create an account with a one-time temporary password. Returns (user, temporary_password)."""
    require_lead(actor)
    clean = validate_new_username(username)
    if role not in ROLES:
        raise BadRequestError("role_invalid", "Role must be lead or member.")
    if await get_user_by_username_ci(db, clean) is not None:
        raise ConflictError("username_taken", _USERNAME_TAKEN)

    temp = generate_temp_password()
    user = User(
        username=clean,
        name=name,
        password_hash=hash_password(temp),
        is_active=True,
        role=role,
        must_change_password=True,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        # A concurrent create won the race; uq_users_username_lower rejected this insert.
        await db.rollback()
        raise ConflictError("username_taken", _USERNAME_TAKEN) from exc
    return user, temp


async def change_password(
    db: AsyncSession, *, user: User, current_password: str, new_password: str
) -> User:
    """The caller changes their own password (D-12). Clears the forced-change flag and bumps
    `token_version` so other sessions die."""
    if not verify_password(current_password, user.password_hash):
        raise BadRequestError("invalid_current_password", "That password is incorrect.")
    check_new_password(user, new_password)
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.token_version = (user.token_version or 0) + 1
    await db.flush()
    return user
