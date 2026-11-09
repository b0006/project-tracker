"""Self-registration through the fixed `/group12` link, gated by GitHub org membership
(Phase 5.1, AUTH-PL-04, -05, -06; D-27..D-32).

The order is fixed (D-28), and the adapter (`POST /auth/register`) runs it step by step:

1. `validate`: the body's rules with no DB (username, name, email, Telegram, GitHub handle,
   password, and the optional time zone of Phase 7). A refusal here never reaches GitHub.
2. `hash_password`: Argon2 in a worker thread, before any transaction (WR-09).
3. `check_github`: `GET /users/{login}` for the numeric id and the canonical login, then the
   strict members call. It runs with **no DB session open** (the network rule): the adapter's
   session has run no statement yet. Only 204 is a member. A 404 from either call is 403
   `not_org_member`. No token, no org, or any other GitHub answer (302, 401, 403, 429, 5xx, a
   timeout, a body that does not make sense) is 503 `registration_unavailable`: fail closed.
4. `create_member`: inside the one BEGIN IMMEDIATE transaction, refuse a GitHub id or login
   already bound to ANY account (active, deactivated or the system one) with 409
   `github_account_taken`, check the other identifiers, create the member, queue the
   confirmation mail, tell every active lead, and write the audit line.

The gate proves org membership, not ownership of the GitHub account (D-31): someone who knows a
member's login could register as them first. The compensating controls are the lead's bell
notice for every registration, the unique `github_user_id` binding (the real member is then
refused and goes to the lead), deactivation as usual, a small private org and the rate limits.
ADR 0021 records the accepted risk.

Services only flush; the adapter commits. Nothing here logs the password, the email, the
Telegram handle or the token: the audit line carries the user id and the GitHub id only.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import timezones
from ..core.config import settings
from ..core.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    ServiceUnavailableError,
    UnprocessableError,
)
from ..core.github_keys import GITHUB_LOGIN_RE
from ..integrations.github_client import GitHubClient, GitHubError, InvalidRepoError
from ..models import GithubUnmappedAccount, User
from ..schemas.signin import RegisterRequest
from . import auth_link_service, notification_service, user_service

log = logging.getLogger("tracker.signin")

NOT_ORG_MEMBER = (
    "This GitHub account is not in the ulbi-project-group-12 organization. Ask your team lead "
    "to add you, then try again."
)
REGISTRATION_UNAVAILABLE = (
    "Registration is temporarily unavailable. Try again later or ask your team lead."
)
GITHUB_ACCOUNT_TAKEN = (
    "This GitHub account already has a tracker account. Sign in instead, or ask your team lead."
)


@dataclass(frozen=True)
class RegistrationInput:
    """The body after the D-19 rules: every value cleaned, nothing looked up yet. `timezone` is
    what `users.timezone` stores (`timezones.stored`: None for the team default)."""

    github_login: str
    username: str
    name: str
    email: str
    password: str
    telegram_handle: str
    timezone: str | None = None


@dataclass(frozen=True)
class PreparedRegistration:
    """`RegistrationInput` with the Argon2 hash; the plaintext stays behind."""

    github_login: str
    username: str
    name: str
    email: str
    telegram_handle: str
    password_hash: str
    timezone: str | None = None


@dataclass(frozen=True)
class GitHubIdentity:
    """The account GitHub vouched for: its numeric id and its canonical login."""

    id: int
    login: str


def _unavailable() -> ServiceUnavailableError:
    return ServiceUnavailableError("registration_unavailable", REGISTRATION_UNAVAILABLE)


def _not_member() -> ForbiddenError:
    return ForbiddenError("not_org_member", NOT_ORG_MEMBER)


def _taken() -> ConflictError:
    return ConflictError("github_account_taken", GITHUB_ACCOUNT_TAKEN)


def validate(data: RegisterRequest) -> RegistrationInput:
    """The body's rules with no DB (D-28 step 1). Raises 400 `username_invalid`,
    `email_invalid`, `telegram_invalid`, `password_too_short`, `password_matches_username`,
    409 `username_taken` for a reserved name, 422 `github_login_invalid`, 422 `invalid_input`
    for a blank name, and 422 `invalid_timezone` (extra `field: "timezone"`) for a zone outside
    the accepted set (Phase 7, D-02, D-03: before Argon2 and before GitHub)."""
    username = user_service.validate_new_username(data.username)
    name = data.name.strip()
    if not name:
        raise UnprocessableError("invalid_input", "Enter your name.")
    email = user_service.clean_email(data.email)
    if email is None:
        raise BadRequestError("email_invalid", user_service._EMAIL_INVALID)
    telegram = user_service.clean_telegram(data.telegram_handle)
    if telegram is None:
        raise BadRequestError("telegram_invalid", user_service._TELEGRAM_INVALID)
    github_login = user_service._clean_github_login(data.github_login)
    if github_login is None:
        raise UnprocessableError("github_login_invalid", user_service._GITHUB_LOGIN_INVALID)
    user_service.check_password_rules(username, data.password)
    zone = timezones.stored(data.timezone)
    return RegistrationInput(
        github_login=github_login,
        username=username,
        name=name,
        email=email,
        password=data.password,
        telegram_handle=telegram,
        timezone=zone,
    )


async def hash_password(inp: RegistrationInput) -> PreparedRegistration:
    """Argon2 in a worker thread (D-28 step 2), before any transaction."""
    return PreparedRegistration(
        github_login=inp.github_login,
        username=inp.username,
        name=inp.name,
        email=inp.email,
        telegram_handle=inp.telegram_handle,
        password_hash=await user_service._hash(inp.password),
        timezone=inp.timezone,
    )


async def check_github(client: GitHubClient | None, login: str) -> GitHubIdentity:
    """The org gate (D-28 step 3, D-29). Call it with no DB session open.

    No client (no `GITHUB_TOKEN`) or a blank `GITHUB_ORG` is 503 `registration_unavailable`.
    `get_user` 404 is 403 `not_org_member` (GitHub has no such account). The members call uses
    GitHub's canonical login: 204 is a member, 404 is 403 `not_org_member`, and anything else is
    503 `registration_unavailable`, as is any `GitHubError`, an org that is not an org handle,
    and a body that does not name the typed account: the `login` must be a GitHub handle equal
    to the typed one apart from letter case, and the `id` a positive integer. Only values GitHub
    returned for this very handle are ever bound."""
    org = (settings.GITHUB_ORG or "").strip()
    if client is None or not org:
        raise _unavailable()
    try:
        data = await client.get_user(login)
        if data is None:
            raise _not_member()
        canonical, github_id = data.get("login"), data.get("id")
        if (
            not isinstance(canonical, str)
            or not GITHUB_LOGIN_RE.fullmatch(canonical)
            or canonical.lower() != login.lower()
            or type(github_id) is not int
            or github_id < 1
        ):
            raise _unavailable()
        if not await client.is_member_strict(org, canonical):
            raise _not_member()
    except (GitHubError, InvalidRepoError):
        # InvalidRepoError: GITHUB_ORG is set but is not an org handle (a misconfiguration).
        raise _unavailable() from None
    return GitHubIdentity(id=github_id, login=canonical)


async def create_member(
    db: AsyncSession, prepared: PreparedRegistration, identity: GitHubIdentity, *, now: datetime
) -> User:
    """Create the self-registered member (D-28 step 4). The first statement opens the BEGIN
    IMMEDIATE transaction, so every check below and the insert hold the write lock together.

    409 `github_account_taken` when the GitHub id or the login (any case) is bound to any
    account, with no active or system filter, and when a concurrent registration wins the unique
    index; then 409 `username_taken`, `email_taken`, `telegram_taken`. The member is active at
    once, always `member`, with no forced password change, the email unverified and
    `self_registered_at` set. An undismissed unmapped-account prompt for the same GitHub id is
    resolved by deleting it. Queues the `verify_email` mail, puts a `member_joined` notice in
    front of every active lead and writes the audit line. Flush only."""
    bound = (
        await db.execute(
            select(User.id)
            .where(
                or_(
                    User.github_user_id == identity.id,
                    func.lower(User.github_login) == func.lower(identity.login),
                )
            )
            .limit(1)
        )
    ).first()
    if bound is not None:
        raise _taken()
    if (
        await user_service.get_user_by_username_ci(db, prepared.username, exclude_system=False)
        is not None
    ):
        raise ConflictError("username_taken", user_service._USERNAME_TAKEN)
    await user_service._check_email_free(db, prepared.email, user_id=None)
    await user_service._check_telegram_free(db, prepared.telegram_handle, user_id=None)

    user = User(
        username=prepared.username,
        name=prepared.name,
        password_hash=prepared.password_hash,
        is_active=True,
        role="member",
        must_change_password=False,
        email=prepared.email,
        email_verified_at=None,
        telegram_handle=prepared.telegram_handle,
        github_login=identity.login,
        github_user_id=identity.id,
        self_registered_at=now,
        timezone=prepared.timezone,
    )
    try:
        # A savepoint, never db.rollback() (WR-13, see user_service.create_user).
        async with db.begin_nested():
            db.add(user)
            await db.flush()
    except IntegrityError as exc:
        # A concurrent registration (or edit) won the race on a unique index.
        if "github" in str(exc.orig):
            raise _taken() from exc
        raise user_service._conflict_from(exc) from exc

    await db.execute(
        delete(GithubUnmappedAccount).where(
            GithubUnmappedAccount.github_user_id == identity.id,
            GithubUnmappedAccount.dismissed_at.is_(None),
        )
    )
    await auth_link_service.issue_verify_link(db, user=user, now=now)
    await notification_service.notify_leads_member_joined(db, subject=user)
    await db.flush()
    log.info("self-registration user=%s github_user_id=%s", user.id, identity.id)
    return user
