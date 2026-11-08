from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, computed_field

from ..core.ticket_keys import format_ticket_key


class EventResponse(BaseModel):
    id: int
    ticket_id: int
    actor_id: int | None
    kind: str
    payload_json: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}

    @computed_field
    @property
    def ticket_key(self) -> str:
        """`UL-{ticket_id}` (D-03); `NotificationResponse.event` carries it too."""
        return format_ticket_key(self.ticket_id)


class NotificationResponse(BaseModel):
    id: int
    user_id: int
    # NULL for a notice with no ticket event behind it (`report_reminder`, D-06); such a row
    # carries `link` instead of `event`.
    event_id: int | None
    # Why this user got it (D-21): mention | review_requested | assigned | watching |
    # report_reminder.
    reason: str = "watching"
    read_at: datetime | None
    created_at: datetime
    event: EventResponse | None = None
    link: str | None = None

    model_config = {"from_attributes": True}


class UnreadCountResponse(BaseModel):
    count: int


class MarkReadRequest(BaseModel):
    ids: list[int]
