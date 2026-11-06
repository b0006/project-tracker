from __future__ import annotations

from pydantic import BaseModel

from .event import EventResponse
from .ticket import TicketResponse


class DashboardStats(BaseModel):
    open: int
    in_progress: int
    blocked: int
    # Count of tickets in the "backlog" view (IDEA + BACKLOG) assigned to the current user.
    my_backlog: int
    # in_review still reported for parity / future use; no current UI widget consumes it.
    in_review: int


class DashboardResponse(BaseModel):
    my_open_tickets: list[TicketResponse]
    my_watched_updates: list[EventResponse]
    stats: DashboardStats
