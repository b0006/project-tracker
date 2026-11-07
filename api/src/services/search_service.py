"""SQLite FTS5 search over tickets (title, body_md) and comments (body_md), shared by REST and
MCP (D-31). Read-only: no writes, no commit.

Two shapes, because the adapters return different things:
- `search` returns snippet hits (one per matching ticket or comment) for the UI;
- `search_ticket_ids` returns ticket ids, deduplicated, best match first, for the MCP tool.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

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


async def search(db: AsyncSession, q: str, *, limit: int) -> list[dict[str, Any]]:
    """Every hit, best first: up to `limit` ticket hits plus up to `limit` comment hits, sorted
    by bm25 rank (lower is better), ties broken by newer ticket. The caller truncates to `limit`
    and reports the untruncated length as the total."""
    match = fts_escape(q)
    if not match:
        return []
    params = {"q": match, "limit": limit}
    tickets_rows = (await db.execute(_TICKETS_SQL, params)).mappings().all()
    comments_rows = (await db.execute(_COMMENTS_SQL, params)).mappings().all()
    combined = [dict(r) for r in list(tickets_rows) + list(comments_rows)]
    combined.sort(key=lambda r: (r["rank"], -int(r["ticket_id"])))
    return combined


async def search_ticket_ids(db: AsyncSession, q: str, *, limit: int) -> list[int]:
    """Up to `limit` matching ticket ids, deduplicated, best match first."""
    match = fts_escape(q)
    if not match:
        return []
    rows = (await db.execute(_TICKET_IDS_SQL, {"q": match, "limit": limit})).all()
    return [r[0] for r in rows]
