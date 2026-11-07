from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

# One cap for every comment writer: REST validates it here, MCP `add_comment` checks the same
# constant (T-03-16: a mention-bearing body can't be unbounded over MCP either).
COMMENT_MAX_CHARS = 100_000


class CommentCreate(BaseModel):
    body_md: str = Field(min_length=1, max_length=COMMENT_MAX_CHARS)


class CommentPatch(BaseModel):
    body_md: str = Field(min_length=1, max_length=COMMENT_MAX_CHARS)


class CommentResponse(BaseModel):
    id: int
    ticket_id: int
    author_id: int
    body_md: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
