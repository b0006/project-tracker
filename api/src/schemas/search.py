from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class SearchHit(BaseModel):
    kind: Literal["ticket", "comment"]
    ticket_id: int
    id: int             # ticket_id when kind==ticket; comment_id when kind==comment
    title: str          # ticket title (for comment hits, the parent ticket's title)
    snippet: str
    rank: float
    created_at: datetime


class SearchResponse(BaseModel):
    items: list[SearchHit]
    total: int
    limit: int
