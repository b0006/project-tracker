from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class EventResponse(BaseModel):
    id: int
    ticket_id: int
    actor_id: Optional[int]
    kind: str
    payload_json: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class NotificationResponse(BaseModel):
    id: int
    user_id: int
    event_id: int
    read_at: Optional[datetime]
    created_at: datetime
    event: EventResponse

    model_config = {"from_attributes": True}


class UnreadCountResponse(BaseModel):
    count: int


class MarkReadRequest(BaseModel):
    ids: list[int]
