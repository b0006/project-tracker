"""/api/v1/tz — ТЗ coverage (Phase 5.3, TZ-01, TZ-02, TZ-04).

A thin adapter over `tz_service`, which owns every rule and the read model MCP shares. Reads are
for any active user; the status write is lead-only, checked in the service before the code is
parsed or looked up (ADR 0010), so MCP and the CLI get the same answer. Only the write commits
(adapters commit, services flush). The reads run no `ensure_current`: item rows carry ticket
`{id, key, title, status}` only, no cycle badges, so they write nothing (RESEARCH Q6).

The handler names drive the generated hooks (`getTzOverview`, `listTzItems`, `getTzItem`,
`updateTzItem`), which collide with no hand-written endpoint. The service module is imported whole
so a handler name never shadows a service function. The list's query parameter is named
`status`, so FastAPI's `status` module is not imported here.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import (
    TzItemList,
    TzItemPatch,
    TzItemRow,
    TzOverview,
    tz_item_row,
    tz_overview_response,
)
from ...services import tz_service

router = APIRouter()

Scope = Literal["required", "all"]
TzStatus = Literal["NOT_STARTED", "IN_PROGRESS", "DONE", "DROPPED"]


@router.get("/tz", response_model=TzOverview)
async def get_tz_overview(
    scope: Scope = "required",
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TzOverview:
    """Coverage overall and per section, the uncovered items and how many items' status differs
    from the suggestion. `scope=required` (the default) leaves optional items out."""
    return tz_overview_response(await tz_service.overview(db, scope=scope))


@router.get("/tz/items", response_model=TzItemList)
async def list_tz_items(
    scope: Scope = "required",
    section: str | None = Query(None, description="A section code like CHAT, any case"),
    status: TzStatus | None = None,
    uncovered: bool = False,
    differs: bool = False,
    q: str | None = Query(
        None, max_length=200, description="Matches the code or the text, any case"
    ),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TzItemList:
    """Every matching item in spec order, unpaged, with its status, the suggestion and its linked
    tickets. A malformed section is 422 `invalid_input`; an unknown one matches nothing."""
    views = await tz_service.list_items(
        db,
        scope=scope,
        section=section,
        status=status,
        uncovered=uncovered,
        differs=differs,
        q=q,
    )
    return TzItemList(items=[tz_item_row(v) for v in views])


@router.get("/tz/items/{code}", response_model=TzItemRow)
async def get_tz_item(
    code: str,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TzItemRow:
    """One item. A malformed code is 422 `invalid_tz_code`, an unknown one 404 `not_found`."""
    return tz_item_row(await tz_service.get_item(db, code))


@router.patch("/tz/items/{code}", response_model=TzItemRow)
async def update_tz_item(
    code: str,
    data: TzItemPatch,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TzItemRow:
    """A lead sets one item's status. A member is 403 `forbidden` before the code is parsed or
    looked up; then a malformed code is 422 `invalid_tz_code`, an unknown one 404 `not_found`, a
    status outside NOT_STARTED, IN_PROGRESS, DONE and DROPPED 422 `invalid_input`. Sending the
    status the item already has changes nothing."""
    view = await tz_service.set_status(db, actor=current_user, code=code, status=data.status)
    await db.commit()
    return tz_item_row(view)
