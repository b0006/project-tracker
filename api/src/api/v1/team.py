"""/api/v1 team views — who runs what this week, what is stuck, the week's and each spec's
progress (D-13..D-17, D-19).

Every handler calls `team_query_service` (the same functions as the MCP tools, so both surfaces
return the same data) and commits, GETs included: the service runs `cycle_service.ensure_current`,
which may close a due cycle (ADR 0014). Everyone sees the team view by design; nothing here
carries a per-person number (D-14).

The handler names drive the generated hook names (`useTeamStatusQuery`, …); keep them distinct
from the hand-written RTK endpoints. The service module is imported whole so a handler name never
shadows a service function.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import SpecProgressResponse, TeamStatusResponse
from ...schemas.team import spec_progress_response, team_status_response
from ...services import cycle_service, team_query_service

router = APIRouter()


@router.get("/team/status", response_model=TeamStatusResponse)
async def team_status(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamStatusResponse:
    """Every active person in name order with their in-progress, in-review and blocked tickets,
    the day they were last active, and Free + a suggested unassigned ticket of the week; the
    stuck tickets (oldest first) and the week's progress."""
    status = await team_query_service.team_status(db)
    await db.commit()  # persist any lazy close (ADR 0014)
    return team_status_response(status)


@router.get("/specs/progress", response_model=SpecProgressResponse)
async def spec_progress(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpecProgressResponse:
    """Closed over total for every `spec:*` label across all tickets."""
    await cycle_service.ensure_current(db)  # the commit rule for every team view (ADR 0014)
    rows = await team_query_service.spec_progress(db)
    await db.commit()
    return spec_progress_response(rows)
