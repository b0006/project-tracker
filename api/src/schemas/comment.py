from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class CommentCreate(BaseModel):
    body_md: str = Field(min_length=1, max_length=100_000)


class CommentPatch(BaseModel):
    body_md: str = Field(min_length=1, max_length=100_000)


class CommentResponse(BaseModel):
    id: int
    ticket_id: int
    author_id: int
    body_md: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
