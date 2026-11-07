"""SQLite FTS5 search over tickets (title, body_md) and comments (body_md), shared by REST and
MCP (D-31). Read-only: no writes, no commit.

Two shapes, because the adapters return different things:
- `search` returns snippet hits (one per matching ticket or comment) for the UI;
- `search_ticket_ids` returns ticket ids, deduplicated, best match first, for the MCP tool.

Exact hit (D-04): when the whole query is a ticket ref (`UL-42`, `ul-42`, `42`, `#42`) and that
ticket exists, it comes first in both shapes, ahead of the FTS hits, and its own FTS ticket hit is
dropped so it is not listed twice (its comment hits stay). A ref for a missing ticket adds nothing.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import UnprocessableError
from ..core.ticket_keys import format_ticket_key, parse_ticket_ref
from ..models import Ticket

_TICKETS_SQL = text(
    """
    SELECT
      'ticket' AS kind,
      t.id AS ticket_id,
      t.id AS id,
      t.title AS title,
      snippet(tickets_fts, 1, '<b>', '</b>', '…', 12) AS snippet,
      bm25(tickets_fts) AS rank,
      t.created_at AS created_at
    FROM tickets_fts
    JOIN tickets t ON t.id = tickets_fts.rowid
    WHERE tickets_fts MATCH :q
    ORDER BY rank
    LIMIT :limit
    """
)

# Comments: body_md, joined to the ticket for its title.
_COMMENTS_SQL = text(
    """
    SELECT
      'comment' AS kind,
      c.ticket_id AS ticket_id,
      c.id AS id,
      t.title AS title,
      snippet(comments_fts, 0, '<b>', '</b>', '…', 12) AS snippet,
      bm25(comments_fts) AS rank,
      c.created_at AS created_at
    FROM comments_fts
    JOIN comments c ON c.id = comments_fts.rowid
    JOIN tickets t ON t.id = c.ticket_id
    WHERE comments_fts MATCH :q
    ORDER BY rank
    LIMIT :limit
    """
)

# Best rank per ticket over its own text and all its comments.
_TICKET_IDS_SQL = text(
    """
    SELECT ticket_id, MIN(rank) AS rank FROM (
      SELECT t.id AS ticket_id, bm25(tickets_fts) AS rank
      FROM tickets_fts JOIN tickets t ON t.id = tickets_fts.rowid
      WHERE tickets_fts MATCH :q
      UNION ALL
      SELECT c.ticket_id AS ticket_id, bm25(comments_fts) AS rank
      FROM comments_fts JOIN comments c ON c.id = comments_fts.rowid
      WHERE comments_fts MATCH :q
    ) GROUP BY ticket_id ORDER BY rank LIMIT :limit
    """
)


def fts_escape(q: str) -> str:
    """FTS5 MATCH is picky about metacharacters. Wrap each term in double quotes."""
    tokens = [t for t in q.strip().split() if t]
    if not tokens:
        return ""
    return " ".join(f'"{t.replace(chr(34), "")}"' for t in tokens)


def _exact_ref(q: str) -> int | None:
    """The ticket id when the whole query is a ticket ref, else None (never raises)."""
    try:
        return parse_ticket_ref(q)
    except UnprocessableError:
        return None


async def _exact_ticket(db: AsyncSession, q: str) -> Any | None:
    ticket_id = _exact_ref(q)
    if ticket_id is None:
        return None
    row = (
        await db.execute(
            select(Ticket.id, Ticket.title, Ticket.created_at).where(Ticket.id == ticket_id)
        )
    ).one_or_none()
    return row


async def search(db: AsyncSession, q: str, *, limit: int) -> list[dict[str, Any]]:
    """Every hit, best first: the exact ref hit (if any), then up to `limit` ticket hits plus up
    to `limit` comment hits, sorted by bm25 rank (lower is better), ties broken by newer ticket.
    Every row carries `ticket_key` and `exact`. The caller truncates to `limit` and reports the
    untruncated length as the total."""
    combined: list[dict[str, Any]] = []
    match = fts_escape(q)
    if match:
        params = {"q": match, "limit": limit}
        tickets_rows = (await db.execute(_TICKETS_SQL, params)).mappings().all()
        comments_rows = (await db.execute(_COMMENTS_SQL, params)).mappings().all()
        combined = [dict(r) for r in list(tickets_rows) + list(comments_rows)]
        combined.sort(key=lambda r: (r["rank"], -int(r["ticket_id"])))
    for r in combined:
        r["exact"] = False

    exact = await _exact_ticket(db, q)
    if exact is not None:
        # A finite rank just below the best FTS hit: JSON has no infinity.
        best = min((float(r["rank"]) for r in combined), default=0.0)
        combined = [
            r for r in combined if not (r["kind"] == "ticket" and r["ticket_id"] == exact.id)
        ]
        combined.insert(
            0,
            {
                "kind": "ticket",
                "ticket_id": exact.id,
                "id": exact.id,
                "title": exact.title,
                "snippet": exact.title,
                "rank": best - 1.0,
                "created_at": exact.created_at,
                "exact": True,
            },
        )
    for r in combined:
        r["ticket_key"] = format_ticket_key(int(r["ticket_id"]))
    return combined


async def search_ticket_ids(db: AsyncSession, q: str, *, limit: int) -> list[int]:
    """Up to `limit` matching ticket ids, deduplicated, best match first; an exact ref hit is
    first (D-04)."""
    ids: list[int] = []
    match = fts_escape(q)
    if match:
        rows = (await db.execute(_TICKET_IDS_SQL, {"q": match, "limit": limit})).all()
        ids = [r[0] for r in rows]
    exact = await _exact_ticket(db, q)
    if exact is not None:
        ids = [exact.id, *(i for i in ids if i != exact.id)]
    return ids[:limit]
