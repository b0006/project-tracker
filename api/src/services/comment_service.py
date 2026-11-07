"""Comment writes shared by REST and MCP (D-08, D-31).

Functions only `flush()`; the REST handler or MCP tool owns `commit()`. Every write goes through
`log_event`, so it shows in the ticket history and notifies watchers. Lookups and 404s stay in
the adapters, which already hold the ticket or comment.

`@username` mentions (D-20, D-21): `mentions.resolve_mentions` picks the active teammates a body
names (never the author), and they reach `log_event` as `extra_recipients={uid: "mention"}`.
An edit pings only the names it adds compared to the previous body. This module never builds a
Notification row and never subscribes a mentioned person as a watcher.

Deleting a comment stays open to every member in phase 1 (D-36, a recorded known gap).
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import ForbiddenError
from ..models import Comment, Ticket, User
from . import mentions
from .event_logger import log_event


async def add_comment(db: AsyncSession, *, ticket: Ticket, author: User, body_md: str) -> Comment:
    c = Comment(ticket_id=ticket.id, author_id=author.id, body_md=body_md)
    db.add(c)
    await db.flush()
    mentioned = await mentions.resolve_mentions(db, body_md, author_id=author.id)
    await log_event(
        db,
        ticket=ticket,
        actor_id=author.id,
        kind="COMMENT_ADD",
        payload={
            "comment_id": c.id,
            "excerpt": body_md[:120],
            "mentions": list(mentioned.values()),
        },
        extra_recipients={uid: "mention" for uid in mentioned},
    )
    return c


async def edit_comment(db: AsyncSession, *, comment: Comment, actor: User, body_md: str) -> Comment:
    """Only the author may edit their comment."""
    if comment.author_id != actor.id:
        raise ForbiddenError("forbidden", "Not your comment")
    # Pitfall 11: only names the edit adds are pinged, so a typo fix never re-notifies anyone.
    old_body = comment.body_md
    before = await mentions.resolve_mentions(db, old_body, author_id=actor.id)
    after = await mentions.resolve_mentions(db, body_md, author_id=actor.id)
    added = {uid: name for uid, name in after.items() if uid not in before}
    comment.body_md = body_md
    ticket = await db.get(Ticket, comment.ticket_id)
    await log_event(
        db,
        ticket=ticket,
        actor_id=actor.id,
        kind="COMMENT_EDIT",
        payload={
            "comment_id": comment.id,
            "excerpt": body_md[:120],
            "mentions": list(added.values()),
        },
        extra_recipients={uid: "mention" for uid in added},
    )
    await db.flush()
    return comment


async def delete_comment(db: AsyncSession, *, comment: Comment, actor: User) -> None:
    comment_id = comment.id
    ticket = await db.get(Ticket, comment.ticket_id)
    await db.delete(comment)
    await db.flush()
    if ticket:
        await log_event(
            db,
            ticket=ticket,
            actor_id=actor.id,
            kind="COMMENT_DELETE",
            payload={"comment_id": comment_id},
        )
