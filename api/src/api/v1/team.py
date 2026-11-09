"""/api/v1 team views — who runs what this week, what is stuck, the week's and each spec's
progress, my work (D-13..D-19), the soft WIP limits (Phase 5.4, D-05) and the lead's runtime
WIP settings (`/team/settings`, D-01a..D-01c).

Every handler calls `team_query_service` (the same functions as the MCP tools, so both surfaces
return the same data) and commits, GETs included: the service runs `cycle_service.ensure_current`,
which may close a due cycle (ADR 0014). Everyone sees the team view by design; the one
per-person number the team views carry is the WIP count against its limit (`GET /wip`, D-05),
otherwise nothing here carries a per-person number (D-14); `/me/work` is the caller's own data
only. The WIP limits only warn: no route here refuses anything because of them. The settings are
read by everyone and written by a lead only (`team_settings_service.update_settings`, which
checks the role first).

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
from ...schemas import (
    MyWorkResponse,
    SpecProgressResponse,
    TeamSettingsPatch,
    TeamSettingsResponse,
    TeamStatusResponse,
    WipResponse,
)
from ...schemas.team import my_work_response, spec_progress_response, team_status_response
from ...schemas.wip import team_settings_response, wip_response
from ...services import cycle_service, team_query_service, team_settings_service, wip_service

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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpecProgressResponse:
    """Closed over total for every `spec:*` label across all tickets, with the doc pages the
    caller may read that carry the label (`docs`); a label only pages carry is a 0/0 row."""
    await cycle_service.ensure_current(db)  # the commit rule for every team view (ADR 0014)
    rows = await team_query_service.spec_progress(db, actor=current_user)
    await db.commit()
    return spec_progress_response(rows)


@router.get("/me/work", response_model=MyWorkResponse)
async def get_my_work(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MyWorkResponse:
    """My week: my active-cycle tickets by status, the unread mentions waiting on me (last 14
    days), my report status (never creates a draft) and the week's progress."""
    work = await team_query_service.my_work(db, actor=current_user)
    await db.commit()  # persist any lazy close (ADR 0014)
    return my_work_response(work)


@router.get("/wip", response_model=WipResponse)
async def get_wip(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WipResponse:
    """The board's WIP read: the effective limits, the team's review queue against its limit
    (`full` at it, `over` past it) and every active person's WIP against theirs. Cheap: five
    small statements (the stored limits, the personal limits, one grouped WIP count, the roster
    and the review count). Read-only and no `ensure_current`, so no commit is needed (no lazy
    close)."""
    return wip_response(await wip_service.snapshot(db))


@router.get("/team/settings", response_model=TeamSettingsResponse)
async def get_team_settings(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamSettingsResponse:
    """The WIP limits in effect, the env defaults, which ones a lead set (`overridden`), the
    personal limits of active teammates and the last 20 changes, newest first. Everyone reads
    it; read-only, so no commit."""
    return team_settings_response(await team_settings_service.get_settings(db))


@router.patch("/team/settings", response_model=TeamSettingsResponse)
async def patch_team_settings(
    data: TeamSettingsPatch,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamSettingsResponse:
    """A lead changes the WIP limits with the `revision` they loaded: only the fields sent change,
    null goes back to the env default (`wip`) or removes a personal limit (`overrides`). For any
    body that parses as JSON a member is 403 `forbidden` before any check of it (an empty body
    or malformed JSON is 422 from the framework first). Then, in order: a key other than
    `revision`, `wip` and `overrides` (or a body that is not an object) is 422 `invalid_input`;
    no `revision` is 422 `revision_required`, an old one 409 `stale_settings` (body adds the
    current `revision`); a bad shape or more than 50 overrides is 422 `invalid_input`; a bad
    value is 422 `invalid_wip_limit` (body adds `field`, `min`, `max`); a bad person is 422
    `invalid_wip_override` (body adds `user_id`, null when it is not a whole number from 1 to
    2**63-1). A patch that changes nothing keeps the revision; every change is kept in
    `history`."""
    view = await team_settings_service.update_settings(
        db, actor=current_user, patch=data.model_dump(exclude_unset=True)
    )
    await db.commit()
    return team_settings_response(view)
