"""`@username` mentions in comments (D-20, MENT-01).

Pure parsing plus one resolver query; the server alone decides who is notified. The token rule
mirrors `user_service.USERNAME_NEW_RE` (`[A-Za-z0-9._-]{2,32}`): the lookbehind keeps e-mail
addresses (`ivan@example.com`), `@@ivan` and a name glued to a word (`тест@ivan`) from matching,
and the lookahead rejects a token longer than 32 characters instead of cutting it.

Code never mentions anyone: fenced blocks (```` ``` ```` and `~~~`, to the matching fence, or to
the end when unclosed) and inline code spans are stripped before matching. Indented 4-space code
is not stripped (RESEARCH A10).

Resolution is case-insensitive (`func.lower` on the stored side, as `get_user_by_username_ci`
does; tokens are ASCII, so both sides fold alike), keeps active users only and never the author.
A token ending in `.`, `-` or `_` that matches nobody as typed is retried without that tail, so
`@ivan.` at the end of a sentence reaches `ivan`. The resolved ids reach
`log_event(extra_recipients=…)` from `comment_service`; nothing here writes a row.
"""

from __future__ import annotations

import re

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import User

MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9._-]{2,32})(?![A-Za-z0-9._-])")

# A fence opens on a line indented by at most 3 spaces with 3+ backticks or tildes. A backtick
# fence's info string may not contain a backtick (CommonMark), so "```x```" stays inline code.
_FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
# An inline code span: a run of N backticks, then the shortest text up to a run of exactly N.
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.DOTALL)
_TRAILING = ".-_"


def strip_code(body: str) -> str:
    """The body with fenced code blocks and inline code spans blanked out."""
    kept: list[str] = []
    fence: str | None = None
    for line in (body or "").split("\n"):
        if fence is not None:
            stripped = line.lstrip(" ")
            indent = len(line) - len(stripped)
            run = len(stripped) - len(stripped.lstrip(fence[0]))
            if indent <= 3 and run >= len(fence) and not stripped[run:].strip():
                fence = None
            kept.append("")
            continue
        m = _FENCE_OPEN.match(line)
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
            kept.append("")
            continue
        kept.append(line)
    return _INLINE_CODE.sub(" ", "\n".join(kept))


def mention_tokens(body: str) -> list[str]:
    """Mentioned tokens outside code, in first-appearance order, deduplicated
    case-insensitively."""
    seen: set[str] = set()
    out: list[str] = []
    for m in MENTION_RE.finditer(strip_code(body)):
        token = m.group(1)
        key = token.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(token)
    return out


def _fallback(token: str) -> str | None:
    """`ivan.` → `ivan`, or None when there is no tail or too little is left."""
    trimmed = token.rstrip(_TRAILING)
    if trimmed == token or len(trimmed) < 2:
        return None
    return trimmed


async def resolve_mentions(db: AsyncSession, body: str, *, author_id: int) -> dict[int, str]:
    """`{user_id: username}` (the username as stored) of the active users the body mentions,
    in first-appearance order, minus the author. Unknown names are dropped silently."""
    tokens = mention_tokens(body)
    if not tokens:
        return {}
    candidates = {t.lower() for t in tokens}
    candidates.update(f.lower() for t in tokens if (f := _fallback(t)) is not None)
    rows = (
        await db.execute(
            select(User.id, User.username).where(
                func.lower(User.username).in_(sorted(candidates)),
                User.is_active.is_(True),
                User.is_system.is_(False),  # D-18: `@github` notifies nobody
            )
        )
    ).all()
    by_lower = {username.lower(): (uid, username) for uid, username in rows}
    out: dict[int, str] = {}
    for token in tokens:
        hit = by_lower.get(token.lower())
        if hit is None and (f := _fallback(token)) is not None:
            hit = by_lower.get(f.lower())
        if hit is None:
            continue
        uid, username = hit
        if uid == author_id or uid in out:
            continue
        out[uid] = username
    return out
