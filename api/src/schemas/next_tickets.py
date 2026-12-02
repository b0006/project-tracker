"""What can I take next (ADR 0032): the shapes of `GET /me/available-tickets` and
`GET /me/next-tickets`, and the converters from `next_ticket_service` results.

REST returns these models and MCP returns their JSON dump (titles wrapped, `url` added), so both
surfaces carry the same fields. `score` ranks tickets for the caller only; nothing here counts,
scores or ranks people. `history` describes the caller's own past tickets, shown only to them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

from ..core.ticket_keys import format_ticket_key
from .wip import PersonWipState

if TYPE_CHECKING:
    from ..models import Ticket
    from ..services.next_ticket_service import (
        AvailableTicket,
        AvailableView,
        PhaseRef,
        SuggestView,
    )


class NextPhaseRef(BaseModel):
    num: str
    title: str
    started: bool  # its planned window has begun (on track, behind or overdue)
    track: str  # the phase's on-track state (ADR 0031)


class AvailableTicketRow(BaseModel):
    key: str
    id: int
    title: str
    status: str
    area: str
    priority: str
    labels: list[str]
    assignee_ids: list[int]
    assignees: list[str]  # usernames
    phase: NextPhaseRef
    in_current_cycle: bool
    assigned_to_me: bool
    blocks_count: int  # open tickets that need it
    depends_on: list[str]  # every need (all closed, or it would not be available)


class AvailableTicketsResponse(BaseModel):
    cycle_key: str
    total: int  # available before the limit
    tickets: list[AvailableTicketRow]


class SuggestionReason(BaseModel):
    code: str
    points: int
    text: str
    matched: list[str]  # your own past tickets this reason rests on


class SuggestionRow(AvailableTicketRow):
    score: int
    why: str
    matched: list[str]  # your past tickets it matched on (taken ones first)
    reasons: list[SuggestionReason]


class OpenWorkRow(BaseModel):
    key: str
    id: int
    title: str
    status: str
    priority: str


class UpNextRow(BaseModel):
    key: str
    id: int
    title: str
    status: str
    priority: str
    area: str
    phase: NextPhaseRef
    after: list[str]  # your own open tickets it waits for


class HistoryEntry(BaseModel):
    value: str
    tickets: int


class NextHistory(BaseModel):
    tickets: int  # your past tickets the ranking used
    areas: list[HistoryEntry]
    labels: list[HistoryEntry]


class NextTicketsResponse(BaseModel):
    cycle_key: str
    in_progress: list[OpenWorkRow]
    wip: PersonWipState
    advice: str
    suggestions: list[SuggestionRow]
    up_next: list[UpNextRow]
    available_total: int
    history: NextHistory


def _phase(p: PhaseRef) -> NextPhaseRef:
    return NextPhaseRef(num=p.num, title=p.title, started=p.started, track=p.track)


def _row_fields(a: AvailableTicket) -> dict:
    t = a.ticket
    users = list(t.assignees or [])
    return {
        "key": format_ticket_key(t.id),
        "id": t.id,
        "title": t.title,
        "status": t.status,
        "area": t.area,
        "priority": t.priority,
        "labels": t.label_list,
        "assignee_ids": [u.id for u in users],
        "assignees": [u.username for u in users],
        "phase": _phase(a.phase),
        "in_current_cycle": a.in_current_cycle,
        "assigned_to_me": a.assigned_to_me,
        "blocks_count": a.blocks_count,
        "depends_on": a.depends_on,
    }


def available_tickets_response(v: AvailableView) -> AvailableTicketsResponse:
    return AvailableTicketsResponse(
        cycle_key=v.cycle_key,
        total=v.total,
        tickets=[AvailableTicketRow(**_row_fields(a)) for a in v.tickets],
    )


def _open(t: Ticket) -> OpenWorkRow:
    return OpenWorkRow(
        key=format_ticket_key(t.id), id=t.id, title=t.title, status=t.status, priority=t.priority
    )


def next_tickets_response(v: SuggestView) -> NextTicketsResponse:
    return NextTicketsResponse(
        cycle_key=v.cycle_key,
        in_progress=[_open(t) for t in v.in_progress],
        wip=PersonWipState(count=v.wip.count, limit=v.wip.limit, over=v.wip.over),
        advice=v.advice,
        suggestions=[
            SuggestionRow(
                **_row_fields(s.item),
                score=s.score,
                why=s.why,
                matched=s.matched,
                reasons=[
                    SuggestionReason(
                        code=r.code, points=r.points, text=r.text, matched=list(r.matched)
                    )
                    for r in s.reasons
                ],
            )
            for s in v.suggestions
        ],
        up_next=[
            UpNextRow(
                key=format_ticket_key(u.ticket.id),
                id=u.ticket.id,
                title=u.ticket.title,
                status=u.ticket.status,
                priority=u.ticket.priority,
                area=u.ticket.area,
                phase=_phase(u.phase),
                after=u.after,
            )
            for u in v.up_next
        ],
        available_total=v.available_total,
        history=NextHistory(
            tickets=v.history_tickets,
            areas=[HistoryEntry(value=e.value, tickets=e.tickets) for e in v.top_areas],
            labels=[HistoryEntry(value=e.value, tickets=e.tickets) for e in v.top_labels],
        ),
    )
