from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class AttachmentResponse(BaseModel):
    id: int
    ticket_id: int | None
    comment_id: int | None
    uploader_id: int
    filename: str
    mime_type: str
    size_bytes: int
    url: str
    created_at: datetime

    model_config = {"from_attributes": True}
