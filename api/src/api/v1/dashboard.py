"""/api/v1/dashboard — my open tickets + watched updates + stats."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.enums import VIEWS
from ...models import ActivityEvent, Ticket, TicketAssignee, User, Watcher
from ...schemas import DashboardResponse, DashboardStats, EventResponse, TicketResponse

router = APIRouter()


def _ticket_to_response(t: Ticket) -> TicketResponse:
    return TicketResponse(
        id=t.id,
        title=t.title,
        body_md=t.body_md,
        area=t.area,
        status=t.status,
        priority=t.priority,
        type=t.type,
        assignees=[u.id for u in (t.assignees or [])],
        reporter_id=t.reporter_id,
        labels=t.labels,
        due_date=t.due_date,
        created_at=t.created_at,
        updated_at=t.updated_at,
        closed_at=t.closed_at,
    )


@router.get("", response_model=DashboardResponse)
async def dashboard(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DashboardResponse:
    active_statuses = VIEWS["active"]

    # "My open tickets" → any ticket where I'm in the assignees list, in the active bucket.
    my_assigned_sub = select(TicketAssignee.ticket_id).where(
        TicketAssignee.user_id == current_user.id
    )
    my_open_stmt = (
        select(Ticket)
        .where(Ticket.id.in_(my_assigned_sub), Ticket.status.in_(active_statuses))
        .order_by(Ticket.updated_at.desc())
        .limit(50)
    )
    my_open = (await db.execute(my_open_stmt)).scalars().all()

    # Updates on tickets I watch — fan-in of activity on any ticket I'm subscribed to,
    # excluding my own actions (those I already know about).
    watched_stmt = (
        select(ActivityEvent)
        .join(Watcher, Watcher.ticket_id == ActivityEvent.ticket_id)
        .where(Watcher.user_id == current_user.id, ActivityEvent.actor_id != current_user.id)
        .order_by(ActivityEvent.created_at.desc())
        .limit(20)
    )
    watched = (await db.execute(watched_stmt)).scalars().all()

    # Stats (global counts by status, plus done-this-week)
    def _count_where(*preds):
        stmt = select(func.count()).select_from(Ticket)
        for p in preds:
            stmt = stmt.where(p)
        return stmt

    open_count = (await db.execute(_count_where(Ticket.status.in_(active_statuses)))).scalar_one()
    in_progress = (await db.execute(_count_where(Ticket.status == "IN_PROGRESS"))).scalar_one()
    in_review = (await db.execute(_count_where(Ticket.status == "IN_REVIEW"))).scalar_one()
    blocked = (await db.execute(_count_where(Ticket.status == "BLOCKED"))).scalar_one()

    # "My backlog" = tickets assigned to me whose status is in the backlog view bucket.
    backlog_statuses = VIEWS["backlog"]
    my_backlog = (
        await db.execute(
            _count_where(
                Ticket.id.in_(my_assigned_sub),
                Ticket.status.in_(backlog_statuses),
            )
        )
    ).scalar_one()

    return DashboardResponse(
        my_open_tickets=[_ticket_to_response(t) for t in my_open],
        my_watched_updates=[EventResponse.model_validate(e) for e in watched],
        stats=DashboardStats(
            open=open_count,
            in_progress=in_progress,
            in_review=in_review,
            blocked=blocked,
            my_backlog=my_backlog,
        ),
    )
