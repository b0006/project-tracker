"""/api/v1/notifications — inbox + mark-read + unread-count.

Ticket notifications carry their event; a notice without one (`report_reminder`, D-06) carries
`event: null` and its `link`.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import ActivityEvent, Notification, User
from ...schemas import (
    EventResponse,
    MarkReadRequest,
    NotificationResponse,
    UnreadCountResponse,
)

router = APIRouter()


@router.get("", response_model=list[NotificationResponse])
async def list_notifications(
    unread: bool | None = None,
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationResponse]:
    stmt = (
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    if unread is True:
        stmt = stmt.where(Notification.read_at.is_(None))
    if unread is False:
        stmt = stmt.where(Notification.read_at.is_not(None))

    rows = (await db.execute(stmt)).scalars().all()
    ids = [n.event_id for n in rows if n.event_id is not None]
    events_by_id: dict[int, ActivityEvent] = {}
    if ids:
        ev_rows = (
            (await db.execute(select(ActivityEvent).where(ActivityEvent.id.in_(ids))))
            .scalars()
            .all()
        )
        events_by_id = {e.id: e for e in ev_rows}

    out: list[NotificationResponse] = []
    for n in rows:
        # A row with no event (the report reminder, D-06) is served with its link. A row whose
        # event is gone is skipped, as before (the FK cascade normally removes it first).
        ev = events_by_id.get(n.event_id) if n.event_id is not None else None
        if n.event_id is not None and ev is None:
            continue
        out.append(
            NotificationResponse(
                id=n.id,
                user_id=n.user_id,
                event_id=n.event_id,
                reason=n.reason,
                read_at=n.read_at,
                created_at=n.created_at,
                event=EventResponse.model_validate(ev) if ev is not None else None,
                link=n.link,
            )
        )
    return out


@router.get("/unread-count", response_model=UnreadCountResponse)
async def unread_count(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UnreadCountResponse:
    stmt = (
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == current_user.id, Notification.read_at.is_(None))
    )
    count = (await db.execute(stmt)).scalar_one()
    return UnreadCountResponse(count=count)


@router.post("/read", status_code=204)
async def mark_read(
    data: MarkReadRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    if not data.ids:
        return
    await db.execute(
        update(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.id.in_(data.ids),
            Notification.read_at.is_(None),
        )
        .values(read_at=datetime.now(UTC))
    )
    await db.commit()


@router.post("/read-all", status_code=204)
async def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await db.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    await db.commit()
