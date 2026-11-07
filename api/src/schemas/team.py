"""Team read-model shapes (D-13..D-19): team status (people, stuck tickets, cycle progress), spec
progress, and the converters from `team_query_service` results.

REST returns these models and MCP returns their JSON dump (plus its own extra keys), so both
surfaces carry the same fields and values (DASH-06). No person carries a count, score, percentage
or ranking (D-14): a person is their tickets, their last active day and whether they are free.
Stuck is a flag on tickets only (`stuck_days`), never on a person (D-15). `open_prs` and
`prs_waiting_review` stay empty until Phase 4 (GitHub).
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from .report import ReportCycleInfo

if TYPE_CHECKING:
    from ..services.team_query_service import (
        CycleProgress as CycleProgressRow,
    )
    from ..services.team_query_service import (
        CycleRef,
        PersonRow,
        SpecRow,
        StuckRow,
        TeamStatus,
        TicketRow,
    )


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


class TeamAssignee(BaseModel):
    username: str
    name: str


class StuckTicket(BaseModel):
    """A ticket with no status change for `stuck_days` (>= `stuck_after_days`) team days."""

    key: str
    id: int
    title: str
    status: str
    assignees: list[TeamAssignee]
    stuck_days: int
    last_status_change_on: date  # TEAM_TZ day of the latest status change (or the creation)


class CycleProgress(BaseModel):
    """The active cycle's done over total (every ticket except WONTFIX). Team level only."""

    key: str
    first_day: date
    last_day: date
    done: int
    total: int


class TeamStatusResponse(BaseModel):
    today: date  # TEAM_TZ date, so the UI can say "Active today" without browser time-zone math
    cycle: ReportCycleInfo
    people: list[TeamPerson]
    stuck: list[StuckTicket]
    stuck_after_days: int
    prs_waiting_review: list[dict[str, Any]] = []
    cycle_progress: CycleProgress


class SpecProgressRow(BaseModel):
    label: str
    closed: int  # DONE or WONTFIX
    total: int


class SpecProgressResponse(BaseModel):
    """Open specs first (most open first), then label; fully closed specs last."""

    items: list[SpecProgressRow]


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


def stuck_ticket(row: StuckRow) -> StuckTicket:
    return StuckTicket(
        key=row.key,
        id=row.id,
        title=row.title,
        status=row.status,
        assignees=[TeamAssignee(username=u.username, name=u.name) for u in row.assignees],
        stuck_days=row.stuck_days,
        last_status_change_on=row.last_status_change_on,
    )


def cycle_progress(p: CycleProgressRow) -> CycleProgress:
    return CycleProgress(
        key=p.key, first_day=p.first_day, last_day=p.last_day, done=p.done, total=p.total
    )


def team_status_response(ts: TeamStatus) -> TeamStatusResponse:
    return TeamStatusResponse(
        today=ts.today,
        cycle=team_cycle(ts.cycle),
        people=[team_person(p) for p in ts.people],
        stuck=[stuck_ticket(r) for r in ts.stuck],
        stuck_after_days=ts.stuck_after_days,
        prs_waiting_review=list(ts.prs_waiting_review),
        cycle_progress=cycle_progress(ts.cycle_progress),
    )


def spec_progress_response(rows: list[SpecRow]) -> SpecProgressResponse:
    return SpecProgressResponse(
        items=[SpecProgressRow(label=r.label, closed=r.closed, total=r.total) for r in rows]
    )
