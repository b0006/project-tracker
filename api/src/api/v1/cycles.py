"""/api/v1/cycles — weekly cycles (D-08..D-17).

Every handler commits, GETs included: `cycle_service.ensure_current` may close a due cycle and
carry its tickets, and without the commit that work is rolled back and redone on the next request
(ADR 0014). Authorization lives in `cycle_service` (D-06), so MCP gets the same checks.

The handler names drive the generated hook names (`useGetCycleQuery`, …); keep them distinct from
the hand-written RTK endpoints. The service module is imported whole so a handler name never
shadows a service function.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Body, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.cycle_calendar import first_last_day
from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.ticket_keys import parse_ticket_ref
from ...models import User
from ...schemas import (
    CloseCycleRequest,
    CloseCycleResponse,
    CycleCounts,
    CycleDetailResponse,
    CycleHistoryResponse,
    CycleHistoryRow,
    CycleListResponse,
    CycleResponse,
    PlanItem,
    PlanRequest,
    PlanResponse,
    TicketWriteResponse,
    UnassignedResponse,
)
from ...schemas.wip import wip_warnings_out
from ...services import cycle_service, wip_service
from .ticket_responses import ticket_response, tickets_to_responses

router = APIRouter()

# No length limit on the refs (WR-API-01): the service parses them after its role check, so a
# member gets 403 and anyone else `invalid_cycle_key` / `invalid_ticket_key`, never a bare 422.
_CYCLE_REF = Path(description="current | next | 2026-W46")
_TICKET_REF = Path(description="Ticket key like UL-42, or the bare number")


def cycle_to_response(view: cycle_service.CycleView) -> CycleResponse:
    c = view.cycle
    first_day, last_day = first_last_day(c.iso_year, c.iso_week)
    return CycleResponse(
        id=c.id,
        key=c.key,
        iso_year=c.iso_year,
        iso_week=c.iso_week,
        status=c.status,
        starts_at=c.starts_at,
        ends_at=c.ends_at,
        first_day=first_day,
        last_day=last_day,
        closed_at=c.closed_at,
        is_current=view.is_current,
        is_next=view.is_next,
        summary=c.summary_json,
    )


@router.get("/cycles", response_model=CycleListResponse)
async def list_cycles(
    status: Literal["planned", "active", "closed"] | None = None,
    limit: int = Query(20, ge=1, le=50),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CycleListResponse:
    """Cycles newest first, optionally one status."""
    views = await cycle_service.list_cycles(db, status=status, limit=limit)
    await db.commit()  # persist any lazy close (ADR 0014)
    return CycleListResponse(items=[cycle_to_response(v) for v in views])


@router.get("/cycles/{cycle}", response_model=CycleDetailResponse)
async def get_cycle(
    cycle: str = _CYCLE_REF,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CycleDetailResponse:
    """A cycle with its tickets and counts. `current` exists without anyone creating it."""
    detail = await cycle_service.cycle_detail(db, cycle)
    tickets = await tickets_to_responses(db, detail.tickets)
    await db.commit()  # persist any lazy close (ADR 0014)
    return CycleDetailResponse(
        cycle=cycle_to_response(detail.view),
        tickets=tickets,
        counts=CycleCounts(**detail.counts),
    )


@router.get("/cycles/{cycle}/unassigned", response_model=UnassignedResponse)
async def cycle_unassigned(
    cycle: str = _CYCLE_REF,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UnassignedResponse:
    """Open tickets of the cycle with no assignee: what anyone may take (D-21)."""
    found, tickets = await cycle_service.cycle_unassigned(db, cycle)
    view = await cycle_service.view_of(db, found)
    items = await tickets_to_responses(db, tickets)
    await db.commit()  # persist any lazy close (ADR 0014)
    return UnassignedResponse(cycle=cycle_to_response(view), items=items)


@router.post("/tickets/{ticket_ref}/take", response_model=TicketWriteResponse)
async def take_ticket(
    ticket_ref: str = _TICKET_REF,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TicketWriteResponse:
    """Assign yourself to a ticket nobody owns (D-20). Already yours: no change. Someone else's:
    409 `already_taken`; a closed ticket: 409 `ticket_closed`. The status is left alone.
    `wip_warnings` says when you are now over your WIP limit (D-06); the take is saved anyway."""
    before = await wip_service.ticket_state(db, parse_ticket_ref(ticket_ref))
    ticket = await cycle_service.take_ticket(db, actor=current_user, ref=ticket_ref)
    assert before is not None  # take_ticket raised 404 for a missing ticket
    before_status, before_ids = before
    warnings = await wip_service.warnings_after(
        db,
        actor=current_user,
        ticket_id=ticket.id,
        before_status=before_status,
        before_assignee_ids=before_ids,
        take=True,
    )
    response = await ticket_response(db, ticket)
    await db.commit()
    return TicketWriteResponse(**response.model_dump(), wip_warnings=wip_warnings_out(warnings))


def _history_row(r: cycle_service.HistoryRow) -> CycleHistoryRow:
    return CycleHistoryRow(**r.__dict__)


@router.get("/cycles/{cycle}/history", response_model=CycleHistoryResponse)
async def cycle_history(
    cycle: str = _CYCLE_REF,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CycleHistoryResponse:
    """Planned, added mid-cycle, done, slipped (carried) and removed tickets (D-17)."""
    h = await cycle_service.cycle_history(db, cycle)
    await db.commit()  # persist any lazy close (ADR 0014)
    return CycleHistoryResponse(
        cycle=cycle_to_response(h.view),
        planned=[_history_row(r) for r in h.planned],
        added_mid_cycle=[_history_row(r) for r in h.added_mid_cycle],
        done=[_history_row(r) for r in h.done],
        slipped=[_history_row(r) for r in h.slipped],
        removed=[_history_row(r) for r in h.removed],
        summary=h.summary,
    )


@router.post("/cycles/{cycle}/close", response_model=CloseCycleResponse)
async def close_cycle(
    # Optional body (WR-API-01): a bare POST previews. `Body(default=None)` keeps the schema a
    # plain $ref, so the generated client keeps its `closeCycleRequest` argument.
    data: CloseCycleRequest = Body(default=None),
    cycle: str = _CYCLE_REF,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CloseCycleResponse:
    """Lead-only. Without `confirm: true` (or without a body) this only previews. Closing a closed
    cycle returns its stored summary; closing a planned cycle is 409 `cycle_not_active`."""
    result = await cycle_service.close_cycle(
        db, actor=current_user, cycle_ref=cycle, confirm=bool(data and data.confirm)
    )
    await db.commit()
    return CloseCycleResponse(
        cycle=cycle_to_response(result.view),
        applied=result.applied,
        already_closed=result.already_closed,
        to_carry=result.to_carry,
        finished=result.finished,
        successor_key=result.successor_key,
        summary=result.summary,
    )


@router.post("/cycles/{cycle}/plan", response_model=PlanResponse)
async def plan_cycle(
    data: PlanRequest,
    cycle: str = _CYCLE_REF,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlanResponse:
    """Lead-only. Plan the current or the next cycle: per ticket `add`, `remove` or `skip` with a
    reason. `apply: false` (the default) only previews; the same body with `apply: true` applies
    exactly that (D-19). Past cycles are 409 `cycle_read_only`."""
    result = await cycle_service.plan_cycle(
        db,
        actor=current_user,
        cycle_ref=cycle,
        add=data.add,
        remove=data.remove,
        apply=data.apply,
    )
    await db.commit()
    return PlanResponse(
        cycle=cycle_to_response(result.view),
        items=[PlanItem(**i.__dict__) for i in result.items],
        applied=result.applied,
        added=result.added,
        removed=result.removed,
        skipped=result.skipped,
    )
