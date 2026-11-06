"""Centralized ActivityEvent writer + Notification fan-out.

**Rule**: every ticket mutation must go through `log_event`. Never write ActivityEvent rows directly;
centralizing the fan-out is how we guarantee the assignee+reporter+watchers minus actor get notified.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ActivityEvent, Notification, Ticket, Watcher


async def log_event(
    db: AsyncSession,
    *,
    ticket: Ticket,
    actor_id: Optional[int],
    kind: str,
    payload: Optional[dict] = None,
) -> ActivityEvent:
    event = ActivityEvent(
        ticket_id=ticket.id,
        actor_id=actor_id,
        kind=kind,
        payload_json=payload or {},
    )
    db.add(event)
    await db.flush()  # need event.id for Notifications

    recipients = await _recipients_for(db, ticket=ticket, actor_id=actor_id)
    for uid in recipients:
        db.add(Notification(user_id=uid, event_id=event.id))

    await db.flush()
    return event


async def _recipients_for(
    db: AsyncSession,
    *,
    ticket: Ticket,
    actor_id: Optional[int],
) -> set[int]:
    recipients: set[int] = set()
    # assignees is a list now (multi-assignee)
    for u in (ticket.assignees or []):
        recipients.add(u.id)
    if ticket.reporter_id:
        recipients.add(ticket.reporter_id)
    result = await db.execute(select(Watcher.user_id).where(Watcher.ticket_id == ticket.id))
    recipients.update(result.scalars().all())
    if actor_id is not None:
        recipients.discard(actor_id)
    return recipients
