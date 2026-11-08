"""The primitives over `auth_links` shared by user_service, signin_service and registration
(Phase 5.1, D-06).

The table stores only the sha256 hex of a link token and an HMAC of its code, never a raw secret.
Functions here only `flush()` (or issue a bulk statement); the adapter owns the transaction.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.security import code_mac, generate_link_code, generate_link_token, hash_secret
from ..models import AuthLink, User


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


def link_url(path: str, token: str) -> str:
    """The emailed or copied URL: `PUBLIC_UI_URL` + `path` + `#<token>`. Built only from settings,
    never from the request (no host-header injection), with the token in the fragment so it never
    reaches a proxy log or a Referer (D-08)."""
    return settings.PUBLIC_UI_URL.rstrip("/") + path + "#" + token


async def claim(db: AsyncSession, *, link_id: int, now: datetime, max_attempts: int) -> bool:
    """Spend a link atomically: one conditional UPDATE that sets `used_at` only while the link is
    unused, not superseded, unexpired and under `max_attempts` wrong codes. True only for the one
    caller whose UPDATE changed the row, so two concurrent spends never both succeed."""
    result = await db.execute(
        update(AuthLink)
        .where(
            AuthLink.id == link_id,
            AuthLink.used_at.is_(None),
            AuthLink.superseded_at.is_(None),
            AuthLink.expires_at > now,
            AuthLink.attempts < max_attempts,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    return (result.rowcount or 0) == 1
