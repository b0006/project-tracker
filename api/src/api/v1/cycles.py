"""/api/v1/cycles — weekly cycles (D-08..D-17).

Every handler commits, GETs included: `cycle_service.ensure_current` may close a due cycle and
carry its tickets, and without the commit that work is rolled back and redone on the next request
(ADR 0014). Authorization lives in `cycle_service` (D-06), so MCP gets the same checks.

The handler names drive the generated hook names (`useGetCycleQuery`, …); keep them distinct from
the hand-written RTK endpoints. The service module is imported whole so a handler name never
shadows a service function.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.cycle_calendar import first_last_day
from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import CycleCounts, CycleDetailResponse, CycleResponse
from ...services import cycle_service
from .ticket_responses import ticket_to_response

router = APIRouter()

_CYCLE_REF = Path(max_length=16, description="current | next | 2026-W46")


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


@router.get("/cycles/{cycle}", response_model=CycleDetailResponse)
async def get_cycle(
    cycle: str = _CYCLE_REF,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CycleDetailResponse:
    """A cycle with its tickets and counts. `current` exists without anyone creating it."""
    detail = await cycle_service.cycle_detail(db, cycle)
    await db.commit()  # persist any lazy close (ADR 0014)
    return CycleDetailResponse(
        cycle=cycle_to_response(detail.view),
        tickets=[ticket_to_response(t) for t in detail.tickets],
        counts=CycleCounts(**detail.counts),
    )
