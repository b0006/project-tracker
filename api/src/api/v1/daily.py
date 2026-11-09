"""/api/v1 async daily (Phase 5.4, D-08..D-12): today's own post, the team's day and a person's
(or the team's) history.

A thin adapter over `daily_service` (the same functions the MCP tools call, so both surfaces
return the same data). Everyone signed in reads every daily (D-12). The write has no user and
no day parameter: the post is always the signed-in user's, for the server's `TEAM_TZ` today
(D-10), so nobody can write another person's daily or a past day's. There is no delete.
Handlers commit; the service only flushes, and the reads write nothing.

The handler names drive the generated hook names (`useGetMyDailyQuery`, `usePutMyDailyMutation`,
…); keep them distinct from the hand-written RTK endpoints. The service module is imported whole
so a handler name never shadows a service function.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import (
    DailyDayResponse,
    DailyHistoryResponse,
    DailyPost,
    DailyPut,
    MyDailyResponse,
)
from ...schemas.daily import (
    daily_day_response,
    daily_history_response,
    daily_post,
    my_daily_response,
)
from ...services import daily_service

router = APIRouter()


@router.get("/daily/me", response_model=MyDailyResponse)
async def get_my_daily(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MyDailyResponse:
    """Today's own post (or null) with the team day, the team zone and the revision to send
    back when editing."""
    return my_daily_response(await daily_service.my_post(db, actor=current_user))


@router.put("/daily/me", response_model=DailyPost)
async def put_my_daily(
    body: DailyPut,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DailyPost:
    """Post or edit today's daily. The first save of the day sends no revision and creates it,
    at one above your highest revision on any earlier day (1 for your first post ever), so a
    revision from an earlier day never matches today's post; a revision with no post today is
    409 `stale_daily` (body `revision: null`). An edit needs the revision you loaded. A section
    left out or null keeps today's text and `""` clears it; any other key is 422
    `invalid_input`."""
    post = await daily_service.save_my_post(
        db,
        actor=current_user,
        progress=body.progress,
        blocker=body.blocker,
        help_=body.help,
        revision=body.revision,
    )
    await db.commit()
    return daily_post(post)


@router.get("/daily", response_model=DailyDayResponse)
async def get_daily_day(
    day: str | None = Query(None, description="YYYY-MM-DD or `today` (the default)"),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DailyDayResponse:
    """Every active person in roster order with their post of the day or null, and how many of
    them posted. A day after today, or not a YYYY-MM-DD date, is 422 `invalid_day`."""
    return daily_day_response(await daily_service.day_view(db, day=day))


@router.get("/daily/history", response_model=DailyHistoryResponse)
async def get_daily_history(
    user: str | None = Query(None, description="A user id or `me`; leave out for the team"),
    before: str | None = Query(None, description="YYYY-MM-DD; the window ends the day before"),
    limit: int = Query(daily_service.HISTORY_DEFAULT_DAYS, ge=1, le=daily_service.HISTORY_MAX_DAYS),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DailyHistoryResponse:
    """The posts of the `limit` days before `before` (default: tomorrow, so through today),
    newest day first, and whether older ones exist. An unknown user or the system account is
    404 `not_found`."""
    view = await daily_service.history(
        db, user=user, before=before, limit=limit, actor=current_user
    )
    return daily_history_response(view)
