"""`@username` mentions in comments (D-20, MENT-01).

Pure parsing plus one resolver query; the server alone decides who is notified. The token rule
mirrors `user_service.USERNAME_NEW_RE` (`[A-Za-z0-9._-]{2,32}`), and the lookbehind keeps
e-mail addresses (`ivan@example.com`) and `@@ivan` from matching. Resolution is case-insensitive
(`func.lower` on the stored side, as `get_user_by_username_ci` does) and keeps active users only,
never the author. The resolved ids reach `log_event(extra_recipients=…)` from `comment_service`;
nothing here writes a row.
"""

from __future__ import annotations

import re

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import User

MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9._-]{2,32})")


def mention_tokens(body: str) -> list[str]:
    """Mentioned tokens in first-appearance order, deduplicated case-insensitively."""
    seen: set[str] = set()
    out: list[str] = []
    for m in MENTION_RE.finditer(body or ""):
        token = m.group(1)
        key = token.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(token)
    return out


async def resolve_mentions(db: AsyncSession, body: str, *, author_id: int) -> dict[int, str]:
    """`{user_id: username}` of the active users the body mentions, in first-appearance order,
    minus the author. Unknown names are dropped silently."""
    tokens = mention_tokens(body)
    if not tokens:
        return {}
    rows = (
        await db.execute(
            select(User.id, User.username).where(
                func.lower(User.username).in_([t.lower() for t in tokens]),
                User.is_active.is_(True),
            )
        )
    ).all()
    by_lower = {username.lower(): (uid, username) for uid, username in rows}
    out: dict[int, str] = {}
    for token in tokens:
        hit = by_lower.get(token.lower())
        if hit is None:
            continue
        uid, username = hit
        if uid == author_id or uid in out:
            continue
        out[uid] = username
    return out
