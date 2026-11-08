"""The primitives over `auth_links` shared by user_service, signin_service and registration
(Phase 5.1, D-06).

The table stores only the sha256 hex of a link token and an HMAC of its code, never a raw secret.
Functions here only `flush()` (or issue a bulk statement); the adapter owns the transaction.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import AuthLink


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
