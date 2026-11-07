from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class SearchHit(BaseModel):
    kind: Literal["ticket", "comment"]
    ticket_id: int
    ticket_key: str  # `UL-{ticket_id}` (D-03)
    id: int  # ticket_id when kind==ticket; comment_id when kind==comment
    title: str  # ticket title (for comment hits, the parent ticket's title)
    snippet: str
    rank: float
    created_at: datetime
    exact: bool = False  # the query named this ticket by key or number (D-04); always first


class SearchResponse(BaseModel):
    items: list[SearchHit]
    total: int
    limit: int
