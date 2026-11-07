"""Team read-model shapes (D-13..D-19): team status, and the converters from
`team_query_service` results.

REST returns these models and MCP returns their JSON dump (plus its own extra keys), so both
surfaces carry the same fields and values (DASH-06). No person carries a count, score, percentage
or ranking (D-14): a person is their tickets, their last active day and whether they are free.
`open_prs` stays empty until Phase 4 (GitHub).
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from .report import ReportCycleInfo

if TYPE_CHECKING:
    from ..services.team_query_service import CycleRef, PersonRow, TeamStatus, TicketRow


class TeamTicket(BaseModel):
    """A ticket row on a person card. `stuck_days` is set only when the ticket is stuck."""

    key: str
    id: int
    title: str
    status: str
    priority: str
    stuck_days: int | None


class TeamPerson(BaseModel):
    id: int
    username: str
    name: str
    avatar_color: str | None
    current: list[TeamTicket]
    in_review: list[TeamTicket]
    blocked: list[TeamTicket]
    last_active_on: date | None  # TEAM_TZ day of the latest own activity; None = no activity yet
    free: bool  # nothing in progress and nothing in review
    suggested_next: TeamTicket | None
    open_prs: list[dict[str, Any]] = []


class TeamStatusResponse(BaseModel):
    today: date  # TEAM_TZ date, so the UI can say "Active today" without browser time-zone math
    cycle: ReportCycleInfo
    people: list[TeamPerson]


# ── Converters (the service returns dataclasses; REST and MCP share these) ───


def team_ticket(row: TicketRow) -> TeamTicket:
    return TeamTicket(
        key=row.key,
        id=row.id,
        title=row.title,
        status=row.status,
        priority=row.priority,
        stuck_days=row.stuck_days,
    )


def team_cycle(ref: CycleRef) -> ReportCycleInfo:
    return ReportCycleInfo(key=ref.key, first_day=ref.first_day, last_day=ref.last_day)


def team_person(p: PersonRow) -> TeamPerson:
    return TeamPerson(
        id=p.user.id,
        username=p.user.username,
        name=p.user.name,
        avatar_color=p.user.avatar_color,
        current=[team_ticket(t) for t in p.current],
        in_review=[team_ticket(t) for t in p.in_review],
        blocked=[team_ticket(t) for t in p.blocked],
        last_active_on=p.last_active_on,
        free=p.free,
        suggested_next=team_ticket(p.suggested_next) if p.suggested_next else None,
        open_prs=list(p.open_prs),
    )


def team_status_response(ts: TeamStatus) -> TeamStatusResponse:
    return TeamStatusResponse(
        today=ts.today,
        cycle=team_cycle(ts.cycle),
        people=[team_person(p) for p in ts.people],
    )
