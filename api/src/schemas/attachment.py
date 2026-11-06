from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class AttachmentResponse(BaseModel):
    id: int
    ticket_id: Optional[int]
    comment_id: Optional[int]
    uploader_id: int
    filename: str
    mime_type: str
    size_bytes: int
    url: str
    created_at: datetime

    model_config = {"from_attributes": True}
