"""/api/v1/labels — distinct labels across all tickets (for autocomplete)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User

router = APIRouter()


@router.get("", response_model=list[str])
async def list_labels(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[str]:
    # SQLite JSON1's json_each unnests array elements row-by-row. Only string items of an array
    # count (WR-R2-02): a row stored as JSON null, a string or an object, or a non-string item,
    # must not 500 the autocomplete for everyone.
    rows = (
        await db.execute(
            text(
                "SELECT DISTINCT je.value FROM tickets t, json_each(t.labels) je"
                " WHERE json_type(t.labels) = 'array' AND je.type = 'text' ORDER BY je.value"
            )
        )
    ).all()
    return [r[0] for r in rows if r[0]]
