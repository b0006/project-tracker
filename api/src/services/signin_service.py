"""Email-link sign-in (AUTH-PL-02, D-06..D-09, A2), shared by the REST adapters.

A request for a link answers the same way whether or not the address has an account: this
module returns None either way and the adapter sends one constant 202 body. Mail is only queued
in the outbox (D-13), never sent here, so no provider latency shows in the answer; the few extra
DB statements of a live account are hidden by the adapter's minimum answer time
(`EMAIL_LINK_MIN_RESPONSE_SECONDS`, WR-03, Pitfall 12).

Spending a link (the link page's button, or the emailed 6-digit code) fails with one error,
`invalid_link`, for every reason: unknown, used, superseded or expired token, wrong code, unknown
address, deactivated account or the system user. Nothing reveals whether an account exists.

Functions here only flush; the adapter owns the transaction. A wrong code has to keep its
`attempts + 1` even though the answer is an error, so it raises `InvalidLinkAfterWriteError`,
which the adapter commits before re-raising (the `RefreshRefusedAfterWriteError` pattern).

Email confirmation (D-20) lives here too: `verify_email` spends a 48-hour `verify_email` link
without signing anyone in, and `resend_verification` queues another one, capped per user.

So does the lead's one-time sign-in link (D-11): `create_lead_login_link` issues a 24-hour
`lead_login` link for a teammate, returned once to the lead (REST) or the operator (CLI) and
never offered over MCP, because like a temporary password it is a credential.

No token, code, URL or address is ever logged: log lines carry ids only.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.errors import BadRequestError, ConflictError, NotFoundError, RateLimitedError
from ..core.security import code_matches, hash_secret
from ..models import AuthLink, OutboundEmail, User
from . import auth_link_service, email_service, user_service
from .authz import Actor, require_lead

log = logging.getLogger("tracker.signin")

LOGIN_LINK_TTL = timedelta(minutes=15)
# The lead's copied sign-in link lives 24 hours and works once (D-11).
LEAD_LINK_TTL = timedelta(hours=24)
INVALID_LINK = "This sign-in link or code is invalid or has expired. Ask for a new one."
# Purposes a link page's token may sign in with. `verify_email` is unknown here: a 48-hour
# confirmation link must never open a session.
_SIGN_IN_PURPOSES = ("login", "lead_login")


class InvalidLinkError(BadRequestError):
    code = "invalid_link"
    detail = INVALID_LINK


class InvalidLinkAfterWriteError(InvalidLinkError):
    """A refusal that has already flushed a write (a wrong code's `attempts + 1`). The adapter
    must COMMIT before re-raising, or the write is rolled back and the attempt cap never bites."""


async def _count(db: AsyncSession, stmt) -> int:
    return (await db.execute(stmt)).scalar_one()


async def _address_capped(db: AsyncSession, *, user: User, now: datetime) -> bool:
    """Per-address caps (D-12), counted from `auth_links` so they survive a restart."""
    base = (
        select(func.count())
        .select_from(AuthLink)
        .where(
            AuthLink.user_id == user.id,
            AuthLink.purpose == "login",
            func.lower(AuthLink.email) == func.lower(user.email),
        )
    )
    recent = await _count(db, base.where(AuthLink.created_at > now - timedelta(minutes=15)))
    if recent >= settings.EMAIL_LINK_PER_ADDRESS_15M:
        return True
    daily = await _count(db, base.where(AuthLink.created_at > now - timedelta(hours=24)))
    return daily >= settings.EMAIL_LINK_PER_ADDRESS_DAY


async def _global_capped(db: AsyncSession, *, now: datetime) -> bool:
    """The global send caps (D-12) over every queued message, so the provider's free tier holds."""
    base = select(func.count()).select_from(OutboundEmail)
    hourly = await _count(db, base.where(OutboundEmail.created_at > now - timedelta(hours=1)))
    if hourly >= settings.EMAIL_GLOBAL_HOURLY_CAP:
        return True
    daily = await _count(db, base.where(OutboundEmail.created_at > now - timedelta(hours=24)))
    return daily >= settings.EMAIL_GLOBAL_DAILY_CAP


async def request_email_link(db: AsyncSession, *, email: str, now: datetime) -> None:
    """Issue a 15-minute `login` link with a code and queue its mail, when the address belongs
    to an active, non-system user and no cap is reached (D-07). Otherwise do nothing. Returns
    nothing either way, so the adapter cannot leak which case it was. Only flushes."""
    if settings.email_backend == "disabled":
        return
    user = await user_service.get_user_by_email_ci(db, email)
    if user is None or not user.is_active or user.is_system or not user.email:
        return
    if await _address_capped(db, user=user, now=now):
        return
    if await _global_capped(db, now=now):
        log.warning("email-link global cap reached; nothing queued")
        return
    issued = await auth_link_service.create_link(
        db,
        user=user,
        purpose="login",
        ttl=LOGIN_LINK_TTL,
        email=user.email,
        created_by_id=None,
        with_code=True,
        now=now,
    )
    subject, text, body_html = email_service.login_link_message(
        auth_link_service.link_url("/signin/link", issued.token), issued.code or ""
    )
    await email_service.queue(
        db,
        kind="login_link",
        to_email=user.email,
        subject=subject,
        body_text=text,
        body_html=body_html,
        expires_at=issued.row.expires_at,
        now=now,
    )
    log.info("login link issued user=%s link=%s", user.id, issued.row.id)


async def _finish_sign_in(db: AsyncSession, *, link: AuthLink, now: datetime) -> User:
    """After a successful claim: the account must still be able to sign in, and a `login` link
    sent to the user's current address proves that inbox (A2). A `lead_login` link never went
    to an inbox, so it never verifies."""
    user = await db.get(User, link.user_id)
    if user is None or not user.is_active or user.is_system:
        raise InvalidLinkError()
    if (
        link.purpose == "login"
        and user.email_verified_at is None
        and link.email is not None
        and user.email is not None
        and link.email.strip().lower() == user.email.strip().lower()
    ):
        user.email_verified_at = now
        await db.flush()
    log.info("signed in by link user=%s link=%s purpose=%s", user.id, link.id, link.purpose)
    return user


async def consume_link(db: AsyncSession, *, token: str, now: datetime) -> User:
    """Spend a `login` or `lead_login` link by its token (the link page's button, D-09) and
    return the user to sign in. Wrong codes do not count against the token (WR-04). Every
    refusal is `invalid_link`. Only flushes."""
    link = (
        await db.execute(
            select(AuthLink).where(
                AuthLink.token_hash == hash_secret(token),
                AuthLink.purpose.in_(_SIGN_IN_PURPOSES),
            )
        )
    ).scalar_one_or_none()
    if link is None:
        raise InvalidLinkError()
    # No attempts cap here (WR-04): wrong codes, which anyone who knows the address can send,
    # must not kill the 256-bit token in the owner's inbox.
    if not await auth_link_service.claim(db, link_id=link.id, now=now):
        raise InvalidLinkError()
    return await _finish_sign_in(db, link=link, now=now)


async def _wrong_codes_in_last_day(db: AsyncSession, *, user_id: int, now: datetime) -> int:
    """Wrong codes taken by the user's `login` links created in the last 24 h (WR-05)."""
    return await _count(
        db,
        select(func.coalesce(func.sum(AuthLink.attempts), 0)).where(
            AuthLink.user_id == user_id,
            AuthLink.purpose == "login",
            AuthLink.created_at > now - timedelta(hours=24),
        ),
    )


async def sign_in_with_code(db: AsyncSession, *, email: str, code: str, now: datetime) -> User:
    """Spend the newest live `login` link of the address's user with its 6-digit code (D-09) and
    return the user to sign in. A wrong code costs the link one of its `LINK_CODE_MAX_ATTEMPTS`
    and raises `InvalidLinkAfterWriteError`, which the adapter commits first. Once the user's
    links took `LINK_CODE_MAX_WRONG_PER_DAY` wrong codes in 24 h, no code is checked at all
    (WR-05). Every refusal is `invalid_link`. Only flushes."""
    user = await user_service.get_user_by_email_ci(db, email)
    if user is None:
        raise InvalidLinkError()
    if await _wrong_codes_in_last_day(db, user_id=user.id, now=now) >= (
        settings.LINK_CODE_MAX_WRONG_PER_DAY
    ):
        # WR-05: the daily budget is spent; the code is not even compared. The token still works.
        log.warning("sign-in code budget spent user=%s", user.id)
        raise InvalidLinkError()
    link = (
        await db.execute(
            select(AuthLink)
            .where(
                AuthLink.user_id == user.id,
                AuthLink.purpose == "login",
                AuthLink.used_at.is_(None),
                AuthLink.superseded_at.is_(None),
                AuthLink.expires_at > now,
                AuthLink.attempts < settings.LINK_CODE_MAX_ATTEMPTS,
            )
            .order_by(AuthLink.created_at.desc(), AuthLink.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if link is None:
        raise InvalidLinkError()
    if not code_matches(link.code_hash, link.id, code):
        link.attempts += 1
        await db.flush()
        log.info("wrong sign-in code link=%s attempts=%s", link.id, link.attempts)
        raise InvalidLinkAfterWriteError()
    if not await auth_link_service.claim(
        db, link_id=link.id, now=now, max_attempts=settings.LINK_CODE_MAX_ATTEMPTS
    ):
        raise InvalidLinkError()
    return await _finish_sign_in(db, link=link, now=now)


async def verify_email(db: AsyncSession, *, token: str, now: datetime) -> User:
    """Spend a `verify_email` link by its token (the `/verify-email` page's button, D-20) and mark
    the address confirmed. Public and session-free: it never signs anyone in. The link must be
    live, its user active and not the system account, and the address it was sent to must still
    be the user's current email (T-05.1-31). Every refusal is `invalid_link`; a sign-in token is
    unknown here, as a confirmation token is unknown to `consume_link`. Only flushes."""
    link = (
        await db.execute(
            select(AuthLink).where(
                AuthLink.token_hash == hash_secret(token),
                AuthLink.purpose == "verify_email",
            )
        )
    ).scalar_one_or_none()
    if link is None:
        raise InvalidLinkError()
    # A confirmation link has no code, so no attempts cap (WR-09).
    if not await auth_link_service.claim(db, link_id=link.id, now=now):
        raise InvalidLinkError()
    user = await db.get(User, link.user_id)
    if (
        user is None
        or not user.is_active
        or user.is_system
        or link.email is None
        or user.email is None
        or link.email.strip().lower() != user.email.strip().lower()
    ):
        raise InvalidLinkError()
    if user.email_verified_at is None:
        user.email_verified_at = now
        await db.flush()
    log.info("email verified user=%s link=%s", user.id, link.id)
    return user


async def resend_verification(db: AsyncSession, *, user: User, now: datetime) -> None:
    """Queue a new confirmation mail for the caller's own unconfirmed address (D-20). 409
    `email_missing` without an address, 409 `email_already_verified` once it is confirmed, and
    429 `rate_limited` after `VERIFY_RESEND_PER_USER_HOUR` confirmation links in the last hour,
    counted from `auth_links` so the cap survives a restart (D-12, T-05.1-32). Only flushes."""
    if not user.email:
        raise ConflictError("email_missing", "Add an email in Settings first.")
    if user.email_verified_at is not None:
        raise ConflictError("email_already_verified", "Your email is already confirmed.")
    recent = await _count(
        db,
        select(func.count())
        .select_from(AuthLink)
        .where(
            AuthLink.user_id == user.id,
            AuthLink.purpose == "verify_email",
            AuthLink.created_at > now - timedelta(hours=1),
        ),
    )
    if recent >= settings.VERIFY_RESEND_PER_USER_HOUR:
        log.info("verify resend capped user=%s", user.id)
        raise RateLimitedError()
    await auth_link_service.issue_verify_link(db, user=user, now=now)


async def create_lead_login_link(
    db: AsyncSession, *, actor: Actor, user_id: int, now: datetime
) -> tuple[str, datetime]:
    """A lead (or the CLI operator as `SYSTEM`) issues a one-time sign-in link for a teammate
    (D-11) and gets `(url, expires_at)` back once. The link is a 24-hour `lead_login` link with no
    code and no address, so it works whether or not the user has an email, and spending it never
    confirms one (A2). Issuing it supersedes the user's older unused `lead_login` links.

    Lead-only, checked first (before the lookup), so a member learns nothing about ids: 403
    `forbidden`. Then 404 `not_found`, 409 `system_user` for the built-in GitHub account and 409
    `account_deactivated` for an inactive user. One audit line per link, with ids only, never
    the token or the URL (D-22). Only flushes; the adapter commits."""
    require_lead(actor)
    target = await db.get(User, user_id)
    if target is None:
        raise NotFoundError("not_found", "User not found.")
    if target.is_system:
        raise ConflictError("system_user", "The GitHub account is built in and can't be changed.")
    if not target.is_active:
        raise ConflictError(
            "account_deactivated", "This account is deactivated. Reactivate it first."
        )
    issued = await auth_link_service.create_link(
        db,
        user=target,
        purpose="lead_login",
        ttl=LEAD_LINK_TTL,
        email=None,
        created_by_id=actor.id if isinstance(actor, User) else None,
        with_code=False,
        now=now,
    )
    log.info(
        "lead sign-in link created actor=%s target=%s link=%s",
        actor.id if isinstance(actor, User) else "SYSTEM",
        target.id,
        issued.row.id,
    )
    return auth_link_service.link_url("/signin/link", issued.token), issued.row.expires_at
