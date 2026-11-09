"""/api/v1 async daily (Phase 5.4, D-08..D-12): today's own post, written and read back.

A thin adapter over `daily_service` (the same functions the MCP tools call, so both surfaces
return the same data). The write has no user and no day parameter: the post is always the
signed-in user's, for the server's `TEAM_TZ` today (D-10), so nobody can write another person's
daily or a past day's. There is no delete. Handlers commit; the service only flushes.

The handler names drive the generated hook names (`useGetMyDailyQuery`, `usePutMyDailyMutation`,
…); keep them distinct from the hand-written RTK endpoints. The service module is imported whole
so a handler name never shadows a service function.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import DailyPost, DailyPut, MyDailyResponse
from ...schemas.daily import daily_post, my_daily_response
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
    """Post or edit today's daily. The first save of the day creates it (revision 1, whatever
    revision is sent); an edit needs the revision you loaded."""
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
