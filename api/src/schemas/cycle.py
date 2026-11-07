"""Weekly cycle shapes (D-08, D-14, D-17). Keys look like `2026-W46`; `first_day`/`last_day` are
the Monday to Friday planning range, `starts_at`/`ends_at` the full Monday 00:00 → Monday 00:00
window in TEAM_TZ, as UTC instants."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel

from .ticket import TicketResponse


class CycleResponse(BaseModel):
    id: int
    key: str
    iso_year: int
    iso_week: int
    status: str  # planned | active | closed
    starts_at: datetime
    ends_at: datetime
    first_day: date
    last_day: date
    closed_at: datetime | None
    is_current: bool
    is_next: bool
    summary: dict | None  # close-time counts, set when the cycle closes


class CycleCounts(BaseModel):
    tickets: int
    done: int
    unassigned: int


class CycleDetailResponse(BaseModel):
    cycle: CycleResponse
    tickets: list[TicketResponse]
    counts: CycleCounts
