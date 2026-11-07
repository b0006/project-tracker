"""/api/v1/search — FTS5 full-text over tickets + comments (logic in `search_service`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import SearchHit, SearchResponse
from ...services import search_service

router = APIRouter()


@router.get("", response_model=SearchResponse)
async def search(
    q: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(20, ge=1, le=100),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SearchResponse:
    combined = await search_service.search(db, q, limit=limit)
    items = [SearchHit(**r) for r in combined[:limit]]
    return SearchResponse(items=items, total=len(combined), limit=limit)
