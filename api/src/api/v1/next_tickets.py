"""/api/v1 "what can I take next" (ADR 0032): the caller's available tickets and their ranked
suggestions. Both call `next_ticket_service` (the same functions as MCP `available_tickets` and
`suggest_next_tickets`) and commit, GETs included: the service runs
`cycle_service.ensure_current`, which may close a due cycle (ADR 0014). Read-only otherwise; the
data is the caller's own view (no other person's history is read or returned).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas.next_tickets import (
    AvailableTicketsResponse,
    NextTicketsResponse,
    available_tickets_response,
    next_tickets_response,
)
from ...services import next_ticket_service

router = APIRouter()


@router.get("/me/available-tickets", response_model=AvailableTicketsResponse)
async def available_tickets(
    area: str | None = Query(None, description="One ticket area, e.g. FRONTEND"),
    phase: str | None = Query(None, description="A phase number such as 5 or 5.2"),
    limit: int = Query(next_ticket_service.DEFAULT_LIMIT, ge=1, le=next_ticket_service.MAX_LIMIT),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AvailableTicketsResponse:
    """Tickets you can take right now: TODO or BACKLOG, every ticket it needs DONE or WONTFIX,
    nobody else holds it, in an open phase. This week's first, then priority, phase order and
    how many open tickets it unblocks."""
    view = await next_ticket_service.available(
        db, actor=current_user, area=area, phase=phase, limit=limit
    )
    await db.commit()  # persist any lazy close (ADR 0014)
    return available_tickets_response(view)


@router.get("/me/next-tickets", response_model=NextTicketsResponse)
async def next_tickets(
    limit: int = Query(
        next_ticket_service.SUGGEST_DEFAULT, ge=1, le=next_ticket_service.SUGGEST_MAX
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NextTicketsResponse:
    """Your next tickets, ranked from your own history (areas, labels, phases, the work you
    finished) and urgency, each with a `why`; your open work and whether to finish it first;
    and `up_next`, tickets that wait only on your own open work."""
    view = await next_ticket_service.suggest(db, actor=current_user, limit=limit)
    await db.commit()
    return next_tickets_response(view)
