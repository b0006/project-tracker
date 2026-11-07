"""Ticket CRUD + auto-watch + event fan-out."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.enums import CLOSED_STATUSES
from ..core.errors import NotFoundError
from ..core.ticket_keys import format_ticket_key, parse_ticket_ref
from ..models import Ticket, TicketAssignee, User, Watcher
from .event_logger import log_event


async def get_ticket_by_ref(db: AsyncSession, ref: str | int) -> Ticket:
    """Resolve `UL-42`, `42`, `#42` or 42 to the ticket (D-02).

    A malformed ref raises 422 `invalid_ticket_key`; a valid key for a missing ticket raises 404
    `not_found`, never `invalid_ticket_key`.
    """
    ticket_id = parse_ticket_ref(ref)
    ticket = await db.get(Ticket, ticket_id)
    if ticket is None:
        raise NotFoundError("not_found", f"Ticket {format_ticket_key(ticket_id)} not found.")
    return ticket


async def _add_watcher(db: AsyncSession, *, user_id: int, ticket_id: int) -> None:
    exists = await db.execute(
        select(Watcher).where(Watcher.user_id == user_id, Watcher.ticket_id == ticket_id)
    )
    if exists.scalar_one_or_none() is None:
        db.add(Watcher(user_id=user_id, ticket_id=ticket_id))


async def _set_assignees(
    db: AsyncSession, *, ticket: Ticket, user_ids: list[int]
) -> tuple[set[int], set[int]]:
    """Replace the ticket's assignees with `user_ids`. Returns (added, removed) user-id sets."""
    result = await db.execute(
        select(TicketAssignee.user_id).where(TicketAssignee.ticket_id == ticket.id)
    )
    current = set(result.scalars().all())
    desired = set(user_ids)
    added = desired - current
    removed = current - desired
    if removed:
        await db.execute(
            delete(TicketAssignee).where(
                TicketAssignee.ticket_id == ticket.id, TicketAssignee.user_id.in_(removed)
            )
        )
    now = datetime.now(UTC)
    for uid in added:
        db.add(TicketAssignee(ticket_id=ticket.id, user_id=uid, created_at=now))
    return added, removed


async def create_ticket(
    db: AsyncSession,
    *,
    actor: User,
    title: str,
    body_md: str,
    area: str,
    status: str,
    priority: str,
    type: str,
    assignees: list[int],
    labels: list[str],
    due_date: Any,
) -> Ticket:
    ticket = Ticket(
        title=title,
        body_md=body_md,
        area=area,
        status=status,
        priority=priority,
        type=type,
        reporter_id=actor.id,
        labels=labels,
        due_date=due_date,
        closed_at=datetime.now(UTC) if status in CLOSED_STATUSES else None,
    )
    db.add(ticket)
    await db.flush()

    # Assignees
    now = datetime.now(UTC)
    deduped = list(dict.fromkeys(assignees))
    for uid in deduped:
        db.add(TicketAssignee(ticket_id=ticket.id, user_id=uid, created_at=now))

    # Auto-watch: reporter + every assignee (minus duplicates)
    await _add_watcher(db, user_id=actor.id, ticket_id=ticket.id)
    for uid in deduped:
        if uid != actor.id:
            await _add_watcher(db, user_id=uid, ticket_id=ticket.id)
    await db.flush()
    await db.refresh(ticket, attribute_names=["assignees"])

    await log_event(
        db,
        ticket=ticket,
        actor_id=actor.id,
        kind="CREATE",
        payload={"title": title, "assignees": deduped},
    )
    return ticket


_EDITABLE_FIELDS = {"title", "body_md", "area", "status", "priority", "type", "labels", "due_date"}

_KIND_FOR_FIELD = {
    "status": "STATUS_CHANGE",
    "area": "AREA_CHANGE",
    "priority": "PRIORITY_CHANGE",
    "type": "TYPE_CHANGE",
    "labels": "LABEL_CHANGE",
}


async def update_ticket(
    db: AsyncSession,
    *,
    actor: User,
    ticket: Ticket,
    patch: dict[str, Any],
) -> Ticket:
    """Apply a patch dict, write one ActivityEvent per changed field, fan out notifications.

    Non-trivial behaviors:
    - Status transitions into CLOSED_STATUSES set closed_at; out of them clear it.
    - Assignee changes auto-watch the added assignees; emit a single ASSIGNEE_CHANGE event.
    - Unknown fields are ignored (caller should have validated via Pydantic).
    """
    changed: dict[str, tuple[Any, Any]] = {}

    # Assignees are an M2M relationship, handled separately from scalar field diffs.
    assignee_change: tuple[list[int], list[int]] | None = None
    if "assignees" in patch:
        new_ids = list(dict.fromkeys(patch["assignees"] or []))
        current_ids = sorted(a.id for a in (ticket.assignees or []))
        if sorted(new_ids) != current_ids:
            added, _removed = await _set_assignees(db, ticket=ticket, user_ids=new_ids)
            for uid in added:
                if uid != actor.id:
                    await _add_watcher(db, user_id=uid, ticket_id=ticket.id)
            assignee_change = (current_ids, new_ids)
        patch = {k: v for k, v in patch.items() if k != "assignees"}

    for field, new in patch.items():
        if field not in _EDITABLE_FIELDS:
            continue
        old = getattr(ticket, field)
        if old == new:
            continue
        setattr(ticket, field, new)
        changed[field] = (old, new)

    # Status transition side effect
    if "status" in changed:
        new_status = changed["status"][1]
        if new_status in CLOSED_STATUSES and ticket.closed_at is None:
            ticket.closed_at = datetime.now(UTC)
        elif new_status not in CLOSED_STATUSES and ticket.closed_at is not None:
            ticket.closed_at = None

    await db.flush()
    await db.refresh(ticket, attribute_names=["assignees"])

    for field, (old, new) in changed.items():
        kind = _KIND_FOR_FIELD.get(field, "EDIT")
        await log_event(
            db,
            ticket=ticket,
            actor_id=actor.id,
            kind=kind,
            payload={"field": field, "from": _serialize(old), "to": _serialize(new)},
        )
        if field == "status" and new in CLOSED_STATUSES:
            await log_event(db, ticket=ticket, actor_id=actor.id, kind="CLOSE", payload={"to": new})
        if field == "status" and old in CLOSED_STATUSES and new not in CLOSED_STATUSES:
            await log_event(
                db, ticket=ticket, actor_id=actor.id, kind="REOPEN", payload={"to": new}
            )

    if assignee_change is not None:
        before, after = assignee_change
        await log_event(
            db,
            ticket=ticket,
            actor_id=actor.id,
            kind="ASSIGNEE_CHANGE",
            payload={"from": before, "to": after},
        )

    return ticket


def _serialize(v: Any) -> Any:
    """JSON-safe representation of a field value for the payload blob."""
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v
