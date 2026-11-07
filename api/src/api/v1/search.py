"""/api/v1/search — FTS5 full-text over tickets + comments."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import SearchHit, SearchResponse

router = APIRouter()


def _fts_escape(q: str) -> str:
    """FTS5 MATCH is picky about metacharacters. Wrap each term in double quotes."""
    tokens = [t for t in q.strip().split() if t]
    if not tokens:
        return ""
    return " ".join(f'"{t.replace(chr(34), "")}"' for t in tokens)


@router.get("", response_model=SearchResponse)
async def search(
    q: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(20, ge=1, le=100),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SearchResponse:
    match = _fts_escape(q)
    if not match:
        return SearchResponse(items=[], total=0, limit=limit)

    # Tickets: title + body_md
    tickets_sql = text(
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
    # Comments: body_md, joined to ticket for title
    comments_sql = text(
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
    tickets_rows = (await db.execute(tickets_sql, {"q": match, "limit": limit})).mappings().all()
    comments_rows = (await db.execute(comments_sql, {"q": match, "limit": limit})).mappings().all()

    combined = [dict(r) for r in list(tickets_rows) + list(comments_rows)]
    # Lower rank = better in bm25
    combined.sort(key=lambda r: (r["rank"], -int(r["ticket_id"])))
    items = [SearchHit(**r) for r in combined[:limit]]
    return SearchResponse(items=items, total=len(combined), limit=limit)
