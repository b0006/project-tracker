"""Centralized ActivityEvent writer + Notification fan-out.

**Rule**: every ticket mutation must go through `log_event`. Never write ActivityEvent or
Notification rows directly; centralizing the fan-out is how we guarantee the assignees, reporter
and watchers minus the actor get notified.

Every notification carries a `reason` (D-21), one per recipient, the strongest winning:
`mention > review_requested > blocked_on_you > assigned > watching` (`REASON_RANK`). Assignees
are `assigned`, the reporter and watchers are `watching`. Callers add people outside that set with
`extra_recipients={user_id: reason}`: `comment_service` passes `@username` mentions this way
(`{uid: "mention"}`), so a mentioned teammate is notified once with reason `mention` even when
they also watch the ticket, and is never subscribed as a watcher. The actor is removed after the
merge, extras included.

`only_recipients={user_id: reason}` replaces that audience entirely: exactly these people, minus
the actor, are notified (no reporter or watcher fan-out). GitHub automation uses it so a review
turning `changes_requested` or CI turning `failure` reaches the ticket's assignees only (D-17,
reason `blocked_on_you` since Phase 6), and a PR review request reaches the mapped reviewer only
(reason `review_requested`, D-07).

`notify=False` writes the event without any Notification rows, extras included. Cycle carry-over
and auto-add use it (D-13, D-22): the history keeps the move, but nobody's bell rings for
bookkeeping. Note that a NULL actor (the system) is never discarded from the recipients, so
system writes that should not notify must pass `notify=False`.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ActivityEvent, Notification, Ticket, Watcher

# Lower wins (D-21). Unknown reasons rank last, below `watching`. `blocked_on_you` sits between
# `review_requested` and `assigned` (D-07, Phase 6).
REASON_RANK: dict[str, int] = {
    "mention": 0,
    "review_requested": 1,
    "blocked_on_you": 2,
    "assigned": 3,
    "watching": 4,
}


def _put(out: dict[int, str], uid: int, reason: str) -> None:
    """Record `reason` for `uid` unless it already has a stronger one."""
    current = out.get(uid)
    if current is None or REASON_RANK.get(reason, 99) < REASON_RANK.get(current, 99):
        out[uid] = reason


async def log_event(
    db: AsyncSession,
    *,
    ticket: Ticket,
    actor_id: int | None,
    kind: str,
    payload: dict | None = None,
    notify: bool = True,
    extra_recipients: dict[int, str] | None = None,
    only_recipients: dict[int, str] | None = None,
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

    if only_recipients is not None:
        recipients = dict(only_recipients)
    else:
        recipients = await _recipients_for(db, ticket=ticket, actor_id=None)
        for uid, reason in (extra_recipients or {}).items():
            _put(recipients, uid, reason)
    if actor_id is not None:
        recipients.pop(actor_id, None)
    for uid, reason in recipients.items():
        db.add(Notification(user_id=uid, event_id=event.id, reason=reason))

    await db.flush()
    return event


async def _recipients_for(
    db: AsyncSession,
    *,
    ticket: Ticket,
    actor_id: int | None,
) -> dict[int, str]:
    """`{user_id: reason}` for the ticket's own audience: assignees `assigned`, the reporter and
    watchers `watching`, minus the actor when one is given."""
    recipients: dict[int, str] = {}
    # assignees is a list now (multi-assignee)
    for u in ticket.assignees or []:
        _put(recipients, u.id, "assigned")
    if ticket.reporter_id:
        _put(recipients, ticket.reporter_id, "watching")
    result = await db.execute(select(Watcher.user_id).where(Watcher.ticket_id == ticket.id))
    for uid in result.scalars().all():
        _put(recipients, uid, "watching")
    if actor_id is not None:
        recipients.pop(actor_id, None)
    return recipients
