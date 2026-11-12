"""Account lifecycle: create, self password change, lead reset, deactivate/reactivate, role
changes, profile edits, case-insensitive lookup.

Rules (D-06, D-08, D-10, D-12, D-13):
- authorization is checked here (`require_lead`), not only in the adapters;
- functions only `flush()`; the REST handler, MCP tool or CLI command owns `commit()`. A service
  never ends the transaction (no `commit()`, no `rollback()`); to undo its own failed write it
  uses a savepoint (`begin_nested`);
- a temporary password is returned once to the caller and never logged, stored in plaintext or
  attached to an activity event;
- deactivation only blocks access (ACCT-03). It never deletes, anonymizes or reassigns a user's
  tickets, comments, attachments, watches or history.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import timezones
from ..core.errors import (
    AuthenticationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
    RateLimitedError,
    UnprocessableError,
)
from ..core.github_keys import normalize_github_login
from ..core.security import generate_temp_password, hash_password, verify_password
from ..models import ApiToken, GithubUnmappedAccount, User
from . import auth_link_service, telegram_service
from .authz import Actor, require_lead

# Audit lines for profile changes that have no column of their own (Phase 7, A10): ids only.
log = logging.getLogger("tracker.users")

# New and changed usernames only (D-19). Legacy names that do not match are kept as long as they
# are not edited.
USERNAME_NEW_RE = r"^[A-Za-z0-9._-]{2,32}$"
_USERNAME_NEW = re.compile(USERNAME_NEW_RE)

ROLES = ("lead", "member")
MIN_PASSWORD_LENGTH = 10

_USERNAME_TAKEN = "Username already taken, regardless of letter case."
_GITHUB_LOGIN_INVALID = (
    "GitHub handles use letters, numbers and single dashes, up to 39 characters."
)
_GITHUB_LOGIN_TAKEN = "Another account already has this GitHub handle."
_INVITE_NEEDS_HANDLE = "Add a GitHub handle to send an org invite."

# Request keys that need a lead, even on the caller's own account. The GitHub identity (D-19,
# T-04-38): a member who could set their own handle could claim someone else's pull requests.
# The sub-lead flag (Phase 8, D-06a): only the lead makes or unmakes a sub-lead, never the user.
LEAD_ONLY_KEYS = ("github_login", "send_invite", "can_assign")

# Contact fields (D-01, D-02, Phase 5.1). Email: a syntax check without deliverability (no DNS),
# ASCII only so SQLite's ASCII `lower()` and `uq_users_email_lower` agree (T-05.1-14), at most 320
# characters, stored trimmed as typed. Telegram: stored without the leading `@`.
EMAIL_MAX = 320
TELEGRAM_RE = re.compile(r"[A-Za-z0-9_]{5,32}")
_EMAIL_INVALID = "Enter a valid email address, like ivan@example.com."
_EMAIL_TAKEN = "Another account already uses this email."
_TELEGRAM_INVALID = "Telegram usernames use 5–32 letters, numbers or underscores."  # noqa: RUF001
_TELEGRAM_TAKEN = "Another account already uses this Telegram username."

# Every link purpose: a deactivation cancels all of a user's unused links (CR-01).
_LINK_PURPOSES = ("login", "lead_login", "verify_email")

# MCP tools read `me` (any case) as "the caller" (`_resolve_usernames`), so an account named `me`
# could never be assigned or filtered there (WR-04). `github` is the built-in system account's name
# (D-18). Reported as `username_taken`: it is taken, by that alias or that account, and the UI copy
# for the code ("already taken") tells the lead to pick another.
RESERVED_USERNAMES = frozenset({"me", "github"})
_RESERVED_WHY = {
    "me": "MCP reads it as 'me'",
    "github": "it is the built-in GitHub account",
}

# The built-in GitHub account (D-18), with the values migration 0012 inserts. Found by `is_system`,
# never by username: `github-system` is used when a human already owns `github`.
SYSTEM_USERNAME = "github"
SYSTEM_USERNAME_FALLBACK = "github-system"
SYSTEM_NAME = "GitHub"
SYSTEM_PASSWORD_HASH = "!system-account-no-login"  # not an Argon2 hash: verify_password is False


def normalize_username(raw: str) -> str:
    return raw.strip()


def validate_new_username(raw: str) -> str:
    name = normalize_username(raw)
    if not _USERNAME_NEW.fullmatch(name):
        raise BadRequestError(
            "username_invalid",
            "Use 2–32 letters, numbers, dots, dashes or underscores.",  # noqa: RUF001 (UI copy)
        )
    if name.lower() in RESERVED_USERNAMES:  # ASCII-only here, so lower() is the SQLite fold
        raise ConflictError(
            "username_taken",
            f"'{name}' is reserved: {_RESERVED_WHY[name.lower()]}. Choose another username.",
        )
    return name


async def get_user_by_username_ci(
    db: AsyncSession, username: str, *, active_only: bool = False, exclude_system: bool = True
) -> User | None:
    """Case-insensitive lookup. Both sides fold in SQLite (WR-03): its `lower()` folds ASCII only,
    the same rule as `uq_users_username_lower` and 0006's duplicate check. Python's `str.lower()`
    folds Unicode, so a legacy `Иван` was unreachable and `\u212aate` (Kelvin sign) matched `kate`.

    The built-in GitHub account is invisible by default (D-18): login, MCP username resolution and
    the admin tools never find it. Uniqueness checks and the CLI pass `exclude_system=False`."""
    stmt = select(User).where(func.lower(User.username) == func.lower(normalize_username(username)))
    if active_only:
        stmt = stmt.where(User.is_active.is_(True))
    if exclude_system:
        stmt = stmt.where(User.is_system.is_(False))
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_user_by_email_ci(
    db: AsyncSession, email: str, *, exclude_system: bool = True
) -> User | None:
    """The one email lookup (D-05): password sign-in, the email-link request and the code path
    all find the account through it. Case-insensitive with both sides folded in SQLite (WR-03),
    the same rule as `uq_users_email_lower`; the value is trimmed first.

    The built-in GitHub account is invisible by default (D-18), so its email, if one is ever set,
    never signs in. Uniqueness checks pass `exclude_system=False`."""
    stmt = select(User).where(func.lower(User.email) == func.lower(email.strip()))
    if exclude_system:
        stmt = stmt.where(User.is_system.is_(False))
    return (await db.execute(stmt)).scalar_one_or_none()


async def github_system_user(db: AsyncSession) -> User:
    """The built-in GitHub account (D-18): the actor of GitHub-driven changes. Get-or-create, so
    every call returns the same row. Production gets the row from migration 0012; test DBs (built
    with `create_all`, wiped between tests) get it here. Found by `is_system`, never by username.
    BEGIN IMMEDIATE holds the write lock from the first statement, so two callers cannot both
    insert. Only flushes."""
    found = (
        await db.execute(select(User).where(User.is_system.is_(True)).order_by(User.id).limit(1))
    ).scalar_one_or_none()
    if found is not None:
        return found
    taken = await get_user_by_username_ci(db, SYSTEM_USERNAME, exclude_system=False)
    user = User(
        username=SYSTEM_USERNAME_FALLBACK if taken is not None else SYSTEM_USERNAME,
        name=SYSTEM_NAME,
        password_hash=SYSTEM_PASSWORD_HASH,
        is_active=True,
        role="member",
        must_change_password=False,
        token_version=0,
        is_system=True,
    )
    db.add(user)
    await db.flush()
    return user


def _refuse_system(user: User) -> None:
    """Lead admin paths (and the CLI, which goes through them) never touch the built-in GitHub
    account: no password, no role, no deactivation, no profile edit (D-18). Called right after the
    lookup, so authorization still comes first."""
    if user.is_system:
        raise ConflictError("system_user", "The GitHub account is built in and can't be changed.")


async def _verify(plain: str, hashed: str) -> bool:
    """Argon2 in a worker thread, never on the event loop (WR-09)."""
    return await asyncio.to_thread(verify_password, plain, hashed)


async def _hash(plain: str) -> str:
    return await asyncio.to_thread(hash_password, plain)


def check_password_rules(username: str, password: str) -> None:
    """The D-13 rules a new password must meet, without the reuse check (which needs the stored
    hash): 400 `password_too_short` under `MIN_PASSWORD_LENGTH`, 400 `password_matches_username`
    on a casefold match. Pure; registration (05.1-16) and `check_new_password` share it."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise BadRequestError("password_too_short", "Use at least 10 characters.")
    if password.casefold() == username.casefold():
        raise BadRequestError(
            "password_matches_username", "Your password can't be the same as your username."
        )


async def check_new_password(user: User, new_password: str) -> None:
    check_password_rules(user.username, new_password)
    if await _verify(new_password, user.password_hash):
        raise BadRequestError(
            "password_reused", "Choose a password different from your current one."
        )


async def create_user(
    db: AsyncSession,
    *,
    actor: Actor,
    username: str,
    name: str,
    role: str = "member",
    github_login: str | None = None,
    send_invite: bool = False,
    email: str | None = None,
    telegram_handle: str | None = None,
    timezone: str | None = None,
) -> tuple[User, str]:
    """Create an account with a one-time temporary password. Returns (user, temporary_password).
    An optional GitHub handle is set the same way as on edit (`set_github_login`). `send_invite`
    needs a handle (422 `github_login_invalid`); the invite itself is the adapter's, after the
    commit (D-20). An optional email and Telegram handle are set the same way as on edit; the
    email is stored unverified and no mail is sent (D-02). An optional IANA `timezone` is stored
    through `timezones.stored` (Phase 7, D-03: None or the team zone keep the team default; any
    other value must be an accepted name, else 422 `invalid_timezone` and nothing is created)."""
    require_lead(actor)
    clean = validate_new_username(username)
    if role not in ROLES:
        raise BadRequestError("role_invalid", "Role must be lead or member.")
    if await get_user_by_username_ci(db, clean, exclude_system=False) is not None:
        raise ConflictError("username_taken", _USERNAME_TAKEN)
    handle = _clean_github_login(github_login)
    if send_invite and handle is None:
        raise UnprocessableError("github_login_invalid", _INVITE_NEEDS_HANDLE)
    if handle is not None:
        await _check_github_login_free(db, handle, user_id=None)
    # Fail fast on bad contact values, before the Argon2 hash below.
    clean_mail, clean_tg = clean_email(email), clean_telegram(telegram_handle)
    zone = timezones.stored(timezone)

    temp = generate_temp_password()
    user = User(
        username=clean,
        name=name,
        password_hash=await _hash(temp),
        is_active=True,
        role=role,
        must_change_password=True,
        timezone=zone,
    )
    try:
        # WR-13: a savepoint, never db.rollback(). The adapter owns the transaction; a full
        # rollback would discard its other work and expire the actor (lazy loads then fail).
        # `add` goes inside: begin_nested() flushes pending work first, outside the savepoint.
        async with db.begin_nested():
            db.add(user)
            await db.flush()
            if handle is not None:
                await set_github_login(db, actor=actor, target=user, raw=handle)
            if clean_mail is not None:
                await _set_email(db, target=user, raw=clean_mail, now=datetime.now(UTC))
            if clean_tg is not None:
                await _set_telegram(db, target=user, raw=clean_tg)
            await db.flush()
    except IntegrityError as exc:
        # A concurrent create won the race; uq_users_username_lower (or the GitHub handle,
        # email or Telegram index) rejected this insert.
        raise _conflict_from(exc) from exc
    return user, temp


@dataclass(frozen=True)
class PreparedPasswordChange:
    """The DB-free half of a self password change: the new hash, plus the row values it was
    checked against (WR-32)."""

    user_id: int
    new_hash: str
    seen_hash: str
    seen_token_version: int


async def prepare_password_change(
    *,
    user: User,
    current_password: str | None,
    new_password: str,
    skip_current: bool = False,
) -> PreparedPasswordChange:
    """Check the current password and the D-13 rules and hash the new password. Touches no DB.

    `skip_current` is set by the adapter only inside the fresh link window (D-10: forgot password
    is an email-link sign-in, then a new password). Then the current password is not checked; the
    new-password rules always are. Otherwise a missing or wrong `current_password` is 400
    `invalid_current_password`.

    The adapter ends its transaction before calling this (WR-32): under BEGIN IMMEDIATE an open
    transaction holds the SQLite write lock, which every other request needs, and the three Argon2
    runs here take about a second. `apply_password_change` then writes only if nothing changed in
    between, so a lead reset that lands meanwhile is never silently undone (the WR-01 race)."""
    seen_hash, seen_tv = user.password_hash, user.token_version or 0
    if not skip_current and (
        not current_password or not await _verify(current_password, seen_hash)
    ):
        raise BadRequestError("invalid_current_password", "That password is incorrect.")
    await check_new_password(user, new_password)
    return PreparedPasswordChange(
        user_id=user.id,
        new_hash=await _hash(new_password),
        seen_hash=seen_hash,
        seen_token_version=seen_tv,
    )


async def apply_password_change(
    db: AsyncSession, prepared: PreparedPasswordChange, *, now: datetime
) -> User:
    """Write a prepared change with an optimistic compare-and-set on `password_hash` and
    `token_version`. Clears the forced-change flag and bumps `token_version`, so other sessions die,
    and cancels the user's unused `login` and `lead_login` links (A3), so a link that was waiting in
    an inbox cannot sign in after the recovery.

    Re-reads the row with `populate_existing` in this (new) transaction, which holds the write
    lock from its first statement, so the check and the write cannot interleave with another
    writer. A reset, another password change or a deactivation in between changed both values
    and ended this session: 401 `session_revoked` (or `account_deactivated`), nothing written."""
    user = await db.get(User, prepared.user_id, populate_existing=True)
    if user is None or not user.is_active:
        raise AuthenticationError("account_deactivated", "Your account is deactivated.")
    if (
        user.password_hash != prepared.seen_hash
        or (user.token_version or 0) != prepared.seen_token_version
    ):
        raise AuthenticationError("session_revoked", "Your session was revoked. Log in again.")
    user.password_hash = prepared.new_hash
    user.must_change_password = False
    user.token_version = (user.token_version or 0) + 1
    await db.flush()
    await auth_link_service.cancel_links(
        db, user_id=user.id, purposes=("login", "lead_login"), now=now
    )
    return user


async def reset_password(db: AsyncSession, *, actor: Actor, user_id: int) -> tuple[User, str]:
    """A lead (or the CLI operator) resets a teammate's password (D-11). Returns
    (user, temporary_password).

    The lead never chooses or sees a permanent password (SEC-01): the server generates a temporary
    one that the teammate must replace at the next sign-in. Every session dies at once:
    `token_version` is bumped (access and refresh JWTs) and every live API token is revoked. The
    user's unused `login` and `lead_login` links are cancelled too (CR-01): a link session skips
    the current password on change-password, so a leaked link would otherwise undo the reset.
    The Telegram binding goes too (core HI-01): the user's unused Telegram tokens of both
    purposes are superseded and the bound chat is unlinked (`reason` `reset`), so whoever held
    the account keeps no DM channel, no pending bind and, for a lead, no lead-grade Telegram
    identity that could bind the team chat. The user connects Telegram again from Settings. The
    calendar feed is deleted (D-26), so its URL stays dead after the user sets a password."""
    require_lead(actor)
    target = await db.get(User, user_id)
    if target is None:
        raise NotFoundError("not_found", "User not found.")
    _refuse_system(target)
    if isinstance(actor, User) and actor.id == target.id:
        raise BadRequestError("cannot_reset_self", "Change your own password in Settings.")

    temp = generate_temp_password()
    now = datetime.now(UTC)
    target.password_hash = await _hash(temp)
    target.must_change_password = True
    target.token_version = (target.token_version or 0) + 1
    await db.execute(
        update(ApiToken)
        .where(ApiToken.user_id == target.id, ApiToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await auth_link_service.cancel_links(
        db, user_id=target.id, purposes=("login", "lead_login"), now=now
    )
    # A reset evicts whoever had the account: no Telegram channel or pending bind survives it.
    await telegram_service.supersede_tokens(db, user_id=target.id, now=now)
    await telegram_service.unlink_user(db, user_id=target.id, now=now, reason="reset")
    # D-26: the calendar feed URL is a credential too; it dies with the reset and is not
    # restored when the user sets a password (they create a new link in Settings).
    from . import calendar_feed_service  # here: it loads meeting_service, kept off this import

    await calendar_feed_service.revoke_for_user(db, user_id=target.id)
    # A team chat this account bound stays bound (R2-IN-08, a decision): it is the team's chat,
    # not the account's; every lead sees its title on the Team chat line, and a post needs a
    # confirm that names it, so a chat an intruder bound is seen and disconnected, not posted to.
    await db.flush()
    return target, temp


async def _ensure_not_last_active_lead(db: AsyncSession, target: User) -> None:
    """D-03: the team always keeps one active lead. BEGIN IMMEDIATE (D-27) holds the write lock
    from the first statement, so this count and the caller's update cannot interleave with another
    request doing the same."""
    if not (target.is_active and target.role == "lead"):
        return
    active_leads = (
        await db.execute(
            select(func.count())
            .select_from(User)
            .where(User.role == "lead", User.is_active.is_(True))
        )
    ).scalar_one()
    if active_leads <= 1:
        raise ConflictError(
            "last_lead", "The team needs at least one lead. Make someone else a lead first."
        )


async def deactivate_user(db: AsyncSession, *, actor: Actor, user_id: int) -> User:
    """Lead-only. Blocks sign-in, JWTs (token_version bump) and API tokens (is_active), and keeps
    every row the user ever touched. Cancels the user's unused `login`, `lead_login` and
    `verify_email` links (CR-01), supersedes their unused Telegram tokens (A21) and deletes their
    calendar feed (D-26), so a reactivation never revives a link issued before it."""
    require_lead(actor)
    target = await db.get(User, user_id)
    if target is None:
        raise NotFoundError("not_found", "User not found.")
    _refuse_system(target)
    if isinstance(actor, User) and actor.id == target.id:
        raise BadRequestError("cannot_deactivate_self", "You can't deactivate your own account.")
    await _ensure_not_last_active_lead(db, target)
    target.is_active = False
    target.token_version = (target.token_version or 0) + 1
    now = datetime.now(UTC)
    await auth_link_service.cancel_links(db, user_id=target.id, purposes=_LINK_PURPOSES, now=now)
    # A21: the unused Telegram link and team-chat tokens die too. The binding itself is kept;
    # the fan-out and the sender skip inactive users.
    await telegram_service.supersede_tokens(db, user_id=target.id, now=now)
    # D-26: the calendar feed is deleted, so a reactivation does not revive its URL.
    from . import calendar_feed_service  # here: it loads meeting_service, kept off this import

    await calendar_feed_service.revoke_for_user(db, user_id=target.id)
    await db.flush()
    return target


async def reactivate_user(db: AsyncSession, *, actor: Actor, user_id: int) -> User:
    """Lead-only. No token_version bump: the password and API tokens are unchanged, so the old API
    tokens work again (D-17). A lead who suspects compromise resets the password instead."""
    require_lead(actor)
    target = await db.get(User, user_id)
    if target is None:
        raise NotFoundError("not_found", "User not found.")
    _refuse_system(target)
    target.is_active = True
    await db.flush()
    return target


async def set_role(db: AsyncSession, *, actor: Actor, user_id: int, role: str) -> User:
    """Lead-only (D-05). Make someone a lead or a member.

    Order matters (ROLE-02): authorization first, so a member gets `forbidden` for a missing user
    or a bad role too, on REST and MCP alike. Demoting an active lead keeps at least one active
    lead (D-03); the CLI operator (`SYSTEM`) skips only the role check, so it can always grant
    lead but never remove the last one (D-04).

    Roles are read from the DB on every request, so no `token_version` bump: the user's sessions
    and API tokens stay valid and the next request sees the new role (D-16)."""
    require_lead(actor)
    target = await db.get(User, user_id)
    if target is None:
        raise NotFoundError("not_found", "User not found.")
    _refuse_system(target)
    if role not in ROLES:
        raise BadRequestError("role_invalid", "Role must be lead or member.")
    if target.role == "lead" and role != "lead":
        await _ensure_not_last_active_lead(db, target)
    target.role = role
    await db.flush()
    return target


# Only `check_email_change_proof` holds this, so only it can mint an `EmailChangeProof`.
_PROOF_KEY = object()


@dataclass(frozen=True)
class EmailChangeProof:
    """What `check_email_change_proof` hands back once the actor proved a change of their own
    email (D-03): for whom, to which address (folded), and the `token_version` seen then.
    `update_profile` refuses a self email change without a matching one (WR-06), so the rule
    holds for every caller, not just the REST adapter that runs the check today."""

    user_id: int
    email: str | None
    token_version: int
    _key: object = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self._key is not _PROOF_KEY:
            raise TypeError("an EmailChangeProof comes from check_email_change_proof only")


def _is_real_email_change(current: str | None, new: str | None) -> bool:
    """A change in more than letter case; clearing counts."""
    return (new or "").lower() != (current or "").lower()


async def update_profile(
    db: AsyncSession,
    *,
    actor: User,
    user_id: int,
    changes: dict[str, Any],
    email_proof: EmailChangeProof | None = None,
) -> User:
    """Edit username, display name, avatar color, email or Telegram handle. Self, or a lead for
    anyone (SEC-01).

    Authorization comes before the existence check, so a member editing any other id gets
    `forbidden`, whether or not the user exists (ROLE-02). `github_login` (and `send_invite`)
    are lead-only even on the caller's own account (D-19): a member gets `forbidden` and nothing
    changes. `send_invite` needs a handle once the changes are applied (422
    `github_login_invalid`); the invite itself is the adapter's, after the commit (D-20).

    `email` and `telegram_handle` are self-or-lead fields (D-01, D-02): an empty string or null
    clears them. Any real email change stores the address unverified and cancels the user's
    unused `login` and `verify_email` links (A3). A real change of your OWN email needs
    `email_proof` from `check_email_change_proof` (D-03, WR-06), which the adapter runs first,
    outside any transaction (WR-32); without a proof for this user and this address it is 400
    `invalid_current_password` and nothing changes. `current_password` is that proof's input and
    never a profile field. At most `VERIFY_RESEND_PER_USER_HOUR` confirmation links an hour and
    `VERIFY_EMAIL_DAILY_CAP` a day: above that a self change to a new address is 429
    `rate_limited` and nothing is saved (WR-01). With a proof the row is re-read first, and a lead's reset or
    deactivation that landed during the proof ends the request (401 `session_revoked` /
    `account_deactivated`, IN-03). A real self change to an address (not a clear) then queues
    one confirmation mail to the new address (D-03, D-20); a lead changing someone else's email
    queues nothing (D-02).

    `timezone` (Phase 7, D-03) is a self-or-lead field, checked after authorization and the
    lookup: `timezones.stored` turns null or the team zone into NULL (the team default) and
    refuses any other name outside the accepted set with 422 `invalid_timezone`, before anything
    is saved. An effective change logs one INFO audit line with the two ids only (A10).

    `can_assign` (Phase 8, D-06/D-06a), the sub-lead flag, is lead-only even on the caller's own
    account, so a member or a sub-lead gets `forbidden` before the lookup and nothing changes;
    `_refuse_system` already answers 409 `system_user` for the GitHub account. An effective change
    logs one INFO audit line with the target id, the new value and the actor id. A role change
    (`set_role`) leaves the flag as it is (D-11)."""
    changes = {key: value for key, value in changes.items() if key != "current_password"}
    if actor.id != user_id or any(key in changes for key in LEAD_ONLY_KEYS):
        require_lead(actor)
    target = await db.get(User, user_id)
    if target is None:
        raise NotFoundError("not_found", "User not found.")
    _refuse_system(target)
    # Fail fast on a bad zone, before the savepoint (nothing is saved).
    new_zone = timezones.stored(changes["timezone"]) if "timezone" in changes else None
    if actor.id == user_id and "email" in changes:
        new_email = clean_email(changes["email"])
        if email_proof is not None:
            # IN-03: the proof ran outside any transaction, and `expire_on_commit=False` keeps
            # the old row in the identity map. Re-read it: a lead's reset or deactivation that
            # landed meanwhile ended this session, so nothing may be written for it.
            target = await db.get(User, user_id, populate_existing=True)
            if target is None or not target.is_active:
                raise AuthenticationError(
                    "account_deactivated", "This account has been deactivated."
                )
            if (target.token_version or 0) != email_proof.token_version:
                raise AuthenticationError(
                    "session_revoked", "Your session was revoked. Log in again."
                )
        if _is_real_email_change(target.email, new_email):
            _require_email_proof(email_proof, user_id=user_id, new_email=new_email)
            if new_email is not None:
                await _check_confirmation_cap(db, user_id=user_id)

    now = datetime.now(UTC)
    email_changed = False
    zone_changed = False
    flag_changed = False
    try:
        # WR-13: a savepoint, never db.rollback() (see create_user). Opened BEFORE any change:
        # begin_nested() first flushes pending work, and a unique violation raised by that flush
        # would land outside the savepoint and roll back the whole transaction.
        async with db.begin_nested():
            if "username" in changes and changes["username"] is not None:
                new_name = changes["username"]
                # Exact compare: an unchanged legacy username is never re-validated.
                if new_name != target.username:
                    clean = validate_new_username(new_name)
                    other = await get_user_by_username_ci(db, clean, exclude_system=False)
                    if other is not None and other.id != target.id:
                        raise ConflictError("username_taken", _USERNAME_TAKEN)
                    target.username = clean

            if "name" in changes and changes["name"] is not None:
                target.name = changes["name"]
            if "avatar_color" in changes:
                # An explicit null clears the picked color.
                target.avatar_color = changes["avatar_color"]
            if "github_login" in changes:
                await set_github_login(db, actor=actor, target=target, raw=changes["github_login"])
            if "email" in changes:
                email_changed = await _set_email(db, target=target, raw=changes["email"], now=now)
            if "telegram_handle" in changes:
                await _set_telegram(db, target=target, raw=changes["telegram_handle"])
            if "timezone" in changes and new_zone != target.timezone:
                target.timezone = new_zone
                zone_changed = True
            if "can_assign" in changes and bool(changes["can_assign"]) != target.can_assign:
                target.can_assign = bool(changes["can_assign"])
                flag_changed = True
            if changes.get("send_invite") and target.github_login is None:
                raise UnprocessableError("github_login_invalid", _INVITE_NEEDS_HANDLE)
            await db.flush()
    except IntegrityError as exc:
        raise _conflict_from(exc) from exc
    if zone_changed:
        log.info("user %s time zone changed by %s", target.id, actor.id)
    if flag_changed:
        log.info("user %s can_assign set to %s by %s", target.id, target.can_assign, actor.id)
    if email_changed and actor.id == target.id and target.email is not None:
        await auth_link_service.issue_verify_link(db, user=target, now=now)
    return target


async def _check_confirmation_cap(db: AsyncSession, *, user_id: int) -> None:
    """WR-01: a self email change queues a confirmation mail, so it shares the resend caps
    (`VERIFY_RESEND_PER_USER_HOUR` an hour, `VERIFY_EMAIL_DAILY_CAP` a day, counted from
    `auth_links`). Over either: 429 `rate_limited` before anything is saved."""
    if await auth_link_service.confirmation_capped(db, user_id=user_id, now=datetime.now(UTC)):
        raise RateLimitedError()


def _require_email_proof(
    proof: EmailChangeProof | None, *, user_id: int, new_email: str | None
) -> None:
    if (
        proof is None
        or proof.user_id != user_id
        or (proof.email or "") != (new_email or "").lower()
    ):
        raise BadRequestError("invalid_current_password", "That password is incorrect.")


async def check_email_change_proof(
    *, actor: User, user_id: int, changes: dict[str, Any], link_window_open: bool
) -> EmailChangeProof | None:
    """The proof a change of your OWN email needs (D-03, T-05.1-13): without it a stolen session
    could point sign-in links at another inbox. Touches no DB; the adapter ends its transaction
    before calling this, because Argon2 must not run while the SQLite write lock is held (WR-32).

    Applies only when the actor edits their own account, sends `email`, and the cleaned value
    differs from the stored one in more than letter case (clearing counts as a change). Then,
    unless a fresh link session is open (`link_window_open`, 05.1-06), `current_password` must be
    the actor's password: 400 `invalid_current_password` when it is missing or wrong. A lead
    changing someone else's email needs no proof; a lead changing their own does.

    Returns the `EmailChangeProof` to pass to `update_profile`, or None when no proof applies."""
    if actor.id != user_id or "email" not in changes:
        return None
    new_email = clean_email(changes["email"])
    if not _is_real_email_change(actor.email, new_email):
        return None
    if not link_window_open:
        password = changes.get("current_password")
        if not password or not await _verify(password, actor.password_hash):
            raise BadRequestError("invalid_current_password", "That password is incorrect.")
    return EmailChangeProof(
        user_id=actor.id,
        email=(new_email or "").lower() or None,
        token_version=actor.token_version or 0,
        _key=_PROOF_KEY,
    )


def _conflict_from(exc: IntegrityError) -> ConflictError:
    """The 409 for a unique violation that lost a race with a concurrent write."""
    if "uq_users_email_lower" in str(exc.orig):
        return ConflictError("email_taken", _EMAIL_TAKEN)
    if "uq_users_telegram_lower" in str(exc.orig):
        return ConflictError("telegram_taken", _TELEGRAM_TAKEN)
    if "github" in str(exc.orig):
        return ConflictError("github_login_taken", _GITHUB_LOGIN_TAKEN)
    return ConflictError("username_taken", _USERNAME_TAKEN)


def clean_email(raw: str | None) -> str | None:
    """The email as stored: trimmed, as typed (not the validator's normalized form). None or blank
    is None (clears the field). 400 `email_invalid` for non-ASCII input, more than `EMAIL_MAX`
    characters or anything `email_validator` refuses (no deliverability check, no DNS)."""
    if raw is None:
        return None
    stripped = raw.strip()
    if not stripped:
        return None
    if len(stripped) > EMAIL_MAX or not stripped.isascii():
        raise BadRequestError("email_invalid", _EMAIL_INVALID)
    try:
        validate_email(stripped, check_deliverability=False)
    except EmailNotValidError:
        raise BadRequestError("email_invalid", _EMAIL_INVALID) from None
    return stripped


def clean_telegram(raw: str | None) -> str | None:
    """The Telegram handle as stored: spaces and one leading `@` dropped. None or blank is None
    (clears the field). 400 `telegram_invalid` unless it is 5-32 of `[A-Za-z0-9_]`."""
    if raw is None:
        return None
    handle = raw.strip()
    if handle.startswith("@"):
        handle = handle[1:]
    if not handle:
        return None
    if not TELEGRAM_RE.fullmatch(handle):
        raise BadRequestError("telegram_invalid", _TELEGRAM_INVALID)
    return handle


async def _check_email_free(db: AsyncSession, email: str, *, user_id: int | None) -> None:
    """409 `email_taken` when another account (the system one included) holds `email` in any
    case. Both sides fold in SQLite, the same rule as `uq_users_email_lower`.

    Also when `email` equals another account's username in any case (WR-07): legacy usernames
    were email-shaped, and login looks an identifier with `@` up by email first, so such an email
    would shadow that user's password sign-in."""
    stmt = select(User.id).where(
        or_(
            func.lower(User.email) == func.lower(email),
            func.lower(User.username) == func.lower(email),
        )
    )
    if user_id is not None:
        stmt = stmt.where(User.id != user_id)
    if (await db.execute(stmt.limit(1))).first() is not None:
        raise ConflictError("email_taken", _EMAIL_TAKEN)


async def _check_telegram_free(db: AsyncSession, handle: str, *, user_id: int | None) -> None:
    """409 `telegram_taken`, the same rule as `_check_email_free` (`uq_users_telegram_lower`)."""
    stmt = select(User.id).where(func.lower(User.telegram_handle) == func.lower(handle))
    if user_id is not None:
        stmt = stmt.where(User.id != user_id)
    if (await db.execute(stmt.limit(1))).first() is not None:
        raise ConflictError("telegram_taken", _TELEGRAM_TAKEN)


async def _set_email(db: AsyncSession, *, target: User, raw: str | None, now: datetime) -> bool:
    """Set, change or clear `target`'s email (D-02, A3). Only flushes. True for a real change.

    A real change (the folded value differs, clearing included) stores the address unverified
    and cancels the user's unused `login` and `verify_email` links, since they went to the old
    address. A change of letter case only stores the new spelling and keeps the verified state.
    No mail is queued here: `update_profile` queues the confirmation of a self change (D-03)."""
    email = clean_email(raw)
    if email is not None:
        await _check_email_free(db, email, user_id=target.id)
    changed = (email or "").lower() != (target.email or "").lower()
    if changed:
        target.email = email
        target.email_verified_at = None
        await auth_link_service.cancel_links(
            db, user_id=target.id, purposes=("login", "verify_email"), now=now
        )
    else:
        target.email = email
    await db.flush()
    return changed


async def _set_telegram(db: AsyncSession, *, target: User, raw: str | None) -> None:
    """Set, change or clear `target`'s Telegram handle (D-01). Only flushes."""
    handle = clean_telegram(raw)
    if handle is not None:
        await _check_telegram_free(db, handle, user_id=target.id)
    target.telegram_handle = handle
    await db.flush()


def _clean_github_login(raw: str | None) -> str | None:
    try:
        return normalize_github_login(raw)
    except ValueError:
        raise UnprocessableError("github_login_invalid", _GITHUB_LOGIN_INVALID) from None


async def _check_github_login_free(db: AsyncSession, login: str, *, user_id: int | None) -> None:
    """409 when another account (the system one included) holds `login` in any case. Both sides
    fold in SQLite, the same rule as `uq_users_github_login_lower`."""
    stmt = select(User.id).where(func.lower(User.github_login) == func.lower(login))
    if user_id is not None:
        stmt = stmt.where(User.id != user_id)
    if (await db.execute(stmt.limit(1))).first() is not None:
        raise ConflictError("github_login_taken", _GITHUB_LOGIN_TAKEN)


async def set_github_login(
    db: AsyncSession, *, actor: Actor, target: User, raw: str | None
) -> User:
    """Set, change or clear `target`'s GitHub handle (D-19). Lead only; never the built-in
    GitHub account. Only flushes.

    The handle is cleaned (`normalize_github_login`: spaces and one leading `@` dropped, GitHub's
    username rule, 422 `github_login_invalid`) and unique in any case (409
    `github_login_taken`). A different handle clears the bound numeric id, since it may name a
    different GitHub account; a change of letter case only keeps it (GitHub logins are
    case-insensitive). Clearing sets both to null. A handle without a bound id that equals an
    undismissed unmapped account's login binds that account's id and deletes the row, unless
    another user already holds that id (same rule as mapping it from the prompt)."""
    require_lead(actor)
    _refuse_system(target)
    login = _clean_github_login(raw)
    if login is None:
        target.github_login = None
        target.github_user_id = None
        await db.flush()
        return target
    await _check_github_login_free(db, login, user_id=target.id)
    if (target.github_login or "").lower() != login.lower():
        target.github_user_id = None
    target.github_login = login
    if target.github_user_id is None:
        await _bind_unmapped(db, target, login)
    await db.flush()
    return target


async def _bind_unmapped(db: AsyncSession, target: User, login: str) -> None:
    row = (
        await db.execute(
            select(GithubUnmappedAccount)
            .where(
                func.lower(GithubUnmappedAccount.login) == func.lower(login),
                GithubUnmappedAccount.dismissed_at.is_(None),
            )
            .order_by(GithubUnmappedAccount.last_seen.desc(), GithubUnmappedAccount.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None:
        return
    holder = (
        await db.execute(select(User.id).where(User.github_user_id == row.github_user_id).limit(1))
    ).first()
    if holder is not None and holder[0] != target.id:
        return
    target.github_user_id = row.github_user_id
    await db.delete(row)
