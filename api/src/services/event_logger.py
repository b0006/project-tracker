"""Centralized ActivityEvent writer + Notification fan-out.

**Rule**: every ticket mutation must go through `log_event`. Never write ActivityEvent rows directly;
centralizing the fan-out is how we guarantee the assignee+reporter+watchers minus actor get notified.

`notify=False` writes the event without any Notification rows. Cycle carry-over and auto-add use
it (D-13, D-22): the history keeps the move, but nobody's bell rings for bookkeeping. Note that a
NULL actor (the system) is never discarded from the recipients, so system writes that should not
notify must pass `notify=False`.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ActivityEvent, Notification, Ticket, Watcher


async def log_event(
    db: AsyncSession,
    *,
    ticket: Ticket,
    actor_id: int | None,
    kind: str,
    payload: dict | None = None,
    notify: bool = True,
) -> ActivityEvent:
    event = ActivityEvent(
        ticket_id=ticket.id,
        actor_id=actor_id,
        kind=kind,
        payload_json=payload or {},
    )
    db.add(event)
    await db.flush()  # need event.id for Notifications
    if not notify:
        return event

    recipients = await _recipients_for(db, ticket=ticket, actor_id=actor_id)
    for uid in recipients:
        db.add(Notification(user_id=uid, event_id=event.id))

    await db.flush()
    return event


async def _recipients_for(
    db: AsyncSession,
    *,
    ticket: Ticket,
    actor_id: int | None,
) -> set[int]:
    recipients: set[int] = set()
    # assignees is a list now (multi-assignee)
    for u in ticket.assignees or []:
        recipients.add(u.id)
    if ticket.reporter_id:
        recipients.add(ticket.reporter_id)
    result = await db.execute(select(Watcher.user_id).where(Watcher.ticket_id == ticket.id))
    recipients.update(result.scalars().all())
    if actor_id is not None:
        recipients.discard(actor_id)
    return recipients
