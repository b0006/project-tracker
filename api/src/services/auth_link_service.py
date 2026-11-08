"""The primitives over `auth_links` shared by user_service, signin_service and registration
(Phase 5.1, D-06).

The table stores only the sha256 hex of a link token and an HMAC of its code, never a raw secret.
Functions here only `flush()` (or issue a bulk statement); the adapter owns the transaction.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.security import code_mac, generate_link_code, generate_link_token, hash_secret
from ..models import AuthLink, User
from . import email_service

log = logging.getLogger("tracker.signin")

# A confirmation link lives 48 hours and works once (D-20).
VERIFY_LINK_TTL = timedelta(hours=48)


@dataclass(frozen=True)
class IssuedLink:
    """A freshly issued link: the stored row and the raw secrets, which exist only here (they go
    into the email or the lead's modal, never into the DB or a log)."""

    row: AuthLink
    token: str
    code: str | None


async def cancel_links(
    db: AsyncSession, *, user_id: int, purposes: tuple[str, ...], now: datetime
) -> int:
    """Supersede every unused, live link of `user_id` with one of `purposes` (amendment A3): an
    email change cancels `login` and `verify_email`, a password change `login` and `lead_login`.
    The one bulk supersede of unused links. Returns how many rows it marked."""
    result = await db.execute(
        update(AuthLink)
        .where(
            AuthLink.user_id == user_id,
            AuthLink.purpose.in_(purposes),
            AuthLink.used_at.is_(None),
            AuthLink.superseded_at.is_(None),
        )
        .values(superseded_at=now)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount or 0


async def count_links_since(
    db: AsyncSession, *, user_id: int, purpose: str, since: datetime
) -> int:
    """How many links of `purpose` `user_id` was issued after `since`, used or not. Caps counted
    from the table survive a restart (D-12)."""
    return (
        await db.execute(
            select(func.count())
            .select_from(AuthLink)
            .where(
                AuthLink.user_id == user_id,
                AuthLink.purpose == purpose,
                AuthLink.created_at > since,
            )
        )
    ).scalar_one()


async def confirmation_capped(db: AsyncSession, *, user_id: int, now: datetime) -> bool:
    """True once `user_id` was issued `VERIFY_RESEND_PER_USER_HOUR` confirmation links in the
    last hour or `VERIFY_EMAIL_DAILY_CAP` in the last 24 h (D-12, WR-01). The resend route and a
    self email change share it, so together they cannot drain the worker's daily send budget.
    Counted from `auth_links`, used or not, so a restart resets nothing. Registration's one
    confirmation is never capped."""
    hourly = await count_links_since(
        db, user_id=user_id, purpose="verify_email", since=now - timedelta(hours=1)
    )
    if hourly >= settings.VERIFY_RESEND_PER_USER_HOUR:
        return True
    daily = await count_links_since(
        db, user_id=user_id, purpose="verify_email", since=now - timedelta(hours=24)
    )
    return daily >= settings.VERIFY_EMAIL_DAILY_CAP


async def create_link(
    db: AsyncSession,
    *,
    user: User,
    purpose: str,
    ttl: timedelta,
    email: str | None,
    created_by_id: int | None,
    with_code: bool,
    now: datetime,
) -> IssuedLink:
    """Issue one link of `purpose` for `user`, superseding the user's unused links of the same
    purpose first (D-06). Stores only the token's sha256 and, `with_code`, the code's HMAC, which
    is bound to the row id and so is set after the first flush. Only flushes."""
    await cancel_links(db, user_id=user.id, purposes=(purpose,), now=now)
    token = generate_link_token()
    row = AuthLink(
        user_id=user.id,
        purpose=purpose,
        token_hash=hash_secret(token),
        email=email,
        created_by=created_by_id,
        created_at=now,
        expires_at=now + ttl,
        attempts=0,
    )
    db.add(row)
    await db.flush()
    code = None
    if with_code:
        code = generate_link_code()
        row.code_hash = code_mac(row.id, code)
        await db.flush()
    return IssuedLink(row=row, token=token, code=code)


async def issue_verify_link(db: AsyncSession, *, user: User, now: datetime) -> AuthLink:
    """Issue a 48-hour `verify_email` link for `user`'s current address and queue its mail to
    that address (D-03, D-20). The one way to send a confirmation: a self email change, the
    resend route and registration (05.1-16) all call it. Older unused confirmation links of the
    user are superseded by `create_link`. The mail is queued even when the backend is disabled:
    the outbox keeps it until a key is configured (D-13). Only flushes; the caller commits."""
    if not user.email:
        raise ValueError("a confirmation link needs an email address")
    issued = await create_link(
        db,
        user=user,
        purpose="verify_email",
        ttl=VERIFY_LINK_TTL,
        email=user.email,
        created_by_id=None,
        with_code=False,
        now=now,
    )
    subject, text, body_html = email_service.verify_email_message(
        link_url("/verify-email", issued.token)
    )
    await email_service.queue(
        db,
        kind="verify_email",
        to_email=user.email,
        subject=subject,
        body_text=text,
        body_html=body_html,
        expires_at=issued.row.expires_at,
        now=now,
    )
    log.info("verify link issued user=%s link=%s", user.id, issued.row.id)
    return issued.row


def link_url(path: str, token: str) -> str:
    """The emailed or copied URL: `PUBLIC_UI_URL` + `path` + `#<token>`. Built only from settings,
    never from the request (no host-header injection), with the token in the fragment so it never
    reaches a proxy log or a Referer (D-08)."""
    return settings.PUBLIC_UI_URL.rstrip("/") + path + "#" + token


async def claim(
    db: AsyncSession, *, link_id: int, now: datetime, max_attempts: int | None = None
) -> bool:
    """Spend a link atomically: one conditional UPDATE that sets `used_at` only while the link is
    unused, not superseded and unexpired, and, with `max_attempts`, under that many wrong codes.
    True only for the one caller whose UPDATE changed the row, so two concurrent spends never both
    succeed. Only the code path passes `max_attempts`: the 6-digit code is guessable, the 256-bit
    token is not, so wrong codes never kill the token (WR-04)."""
    conditions = [
        AuthLink.id == link_id,
        AuthLink.used_at.is_(None),
        AuthLink.superseded_at.is_(None),
        AuthLink.expires_at > now,
    ]
    if max_attempts is not None:
        conditions.append(AuthLink.attempts < max_attempts)
    result = await db.execute(
        update(AuthLink)
        .where(*conditions)
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    return (result.rowcount or 0) == 1
