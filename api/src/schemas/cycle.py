"""Weekly cycle shapes (D-08, D-14, D-17). Keys look like `2026-W46`; `first_day`/`last_day` are
the Monday to Friday planning range, `starts_at`/`ends_at` the full Monday 00:00 → Monday 00:00
window in TEAM_TZ, as UTC instants."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from .ticket import TicketRefInput, TicketResponse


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


class CycleListResponse(BaseModel):
    items: list[CycleResponse]


class CloseCycleRequest(BaseModel):
    # Without confirm=true the close is only a preview (D-14, MCP-02).
    confirm: bool = False


class CloseCycleResponse(BaseModel):
    cycle: CycleResponse
    applied: bool  # true only when this request closed the cycle
    already_closed: bool  # the cycle was closed before; its stored summary is returned
    to_carry: int  # open tickets that move (or moved) to the successor
    finished: int  # DONE / WONTFIX tickets that stay in the closed cycle
    successor_key: str | None
    summary: dict | None


class CycleHistoryRow(BaseModel):
    ticket_id: int
    key: str  # UL-42
    title: str
    status: str
    assignees: list[int]
    added_at: datetime
    added_mid_cycle: bool
    outcome: str | None  # done | wontfix | carried | removed, or None while still in the cycle
    carried_to: str | None  # cycle key the ticket was carried to
    removed_at: datetime | None


class CycleHistoryResponse(BaseModel):
    """D-17: the five groups, all from cycle_tickets. A ticket may appear in two groups."""

    cycle: CycleResponse
    planned: list[CycleHistoryRow]
    added_mid_cycle: list[CycleHistoryRow]
    done: list[CycleHistoryRow]
    slipped: list[CycleHistoryRow]
    removed: list[CycleHistoryRow]
    summary: dict | None


class UnassignedResponse(BaseModel):
    """D-21: open tickets of the cycle that nobody owns yet; anyone may take one."""

    cycle: CycleResponse
    items: list[TicketResponse]


class PlanRequest(BaseModel):
    """D-19: the same body previews (`apply: false`) and applies (`apply: true`), so the preview
    is exactly what applies. Refs are `UL-42`, `42` or `#42`; each list holds at most 200.

    WR-API-01: no length limit here. `cycle_service.plan_cycle` enforces the 200 cap
    (`invalid_plan`) and parses every ref (`invalid_ticket_key`) after `require_lead`, so a member
    gets 403 first and REST answers the same codes as MCP."""

    add: list[TicketRefInput] = Field(
        default_factory=list
    )  # raw refs: `true` is no key (WR-API-05)
    remove: list[TicketRefInput] = Field(default_factory=list)
    apply: bool = False


class PlanItem(BaseModel):
    key: str  # UL-42, also for a ticket that does not exist
    ticket_id: int | None  # None when the ticket does not exist
    title: str | None
    action: Literal["add", "remove", "skip"]
    # Skip reason: ticket_closed | already_in_cycle | not_in_cycle | in_current_cycle | not_found
    reason: str | None


class PlanResponse(BaseModel):
    cycle: CycleResponse
    items: list[PlanItem]
    applied: bool  # true when the request applied the plan (apply: true)
    added: int
    removed: int
    skipped: int
