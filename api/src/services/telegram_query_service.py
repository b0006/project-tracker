"""The read side of the bot's query commands (Phase 10, ADR 0028, D-05, D-10, D-11).

The worker's poll records `telegram_service.QueryIntent`s in its transaction; after that commit
`worker/telegram_queries.py` opens one short session per batch and asks this module for the
answers. Everything here reads through the existing read models (`cycle_service`,
`dependency_service`, `github_service`, `roadmap_service`, `team_query_service`), so the bot
says what the Team page and the ticket page say. It only flushes, never commits, never writes a
tracker row (no `log_event`, no `notify_user`, no `ticket_service` call) and never imports the
Telegram client. The team chat has no actor: no visibility rule is ever given `SYSTEM`.

- `open_batch(db, now=...)`: the per-batch context (the cached bot name, the link base and a memo
  for one `team_status` per batch).
- `still_allowed(db, intent)`: the intake gate checked again in the answers' session (Pitfall 6):
  the team chat still bound and working, or the private chat still linked to an active,
  non-system user; and the asking user, when the intent names one, still that chat's owner.
- `answer(db, intent, batch=...)`: the plain-text answer of one intent, or None for a command
  with no handler yet.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.bot_commands import parse_refs
from ..core.config import settings
from ..core.ticket_keys import format_ticket_key
from ..integrations import telegram_cards
from ..models import Ticket, User
from . import team_query_service, telegram_service
from .telegram_service import QueryIntent


@dataclass
class Batch:
    """What every answer of one batch shares."""

    now: datetime
    bot_username: str | None
    base_url: str = field(default_factory=lambda: settings.PUBLIC_UI_URL.rstrip("/"))
    _team_status: team_query_service.TeamStatus | None = None

    async def team_status(self, db: AsyncSession) -> team_query_service.TeamStatus:
        """The Team page's model, computed once per batch."""
        if self._team_status is None:
            self._team_status = await team_query_service.team_status(db, now=self.now)
        return self._team_status


async def open_batch(db: AsyncSession, *, now: datetime) -> Batch:
    row = await telegram_service.state(db)
    return Batch(now=now, bot_username=row.bot_username)


async def _linked_user(db: AsyncSession, chat_id: int) -> User | None:
    return (
        await db.execute(
            select(User).where(
                User.telegram_chat_id == chat_id,
                User.is_active.is_(True),
                User.is_system.is_(False),
            )
        )
    ).scalar_one_or_none()


async def still_allowed(db: AsyncSession, intent: QueryIntent) -> bool:
    """The intake gate again, in the answers' session: a binding may have broken or a user been
    unlinked or deactivated between the poll's commit and now."""
    if intent.scope == "team":
        row = await telegram_service.state(db)
        if row.team_chat_id != intent.chat_id or row.team_last_error is not None:
            return False
    elif intent.scope == "private":
        if await _linked_user(db, intent.chat_id) is None:
            return False
    else:
        return False
    if intent.user_id is not None:
        user = await db.get(User, intent.user_id)
        if (
            user is None
            or not user.is_active
            or user.is_system
            or user.telegram_chat_id != intent.asker
        ):
            return False
    return True


Handler = Callable[[AsyncSession, QueryIntent, Batch], Awaitable[str | None]]


def _sorted_names(ticket: Ticket) -> tuple[str, ...]:
    return tuple(sorted((u.name for u in ticket.assignees), key=str.casefold))


async def _ticket_card(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/t UL-12 [UL-13 [UL-14]]` (D-10)."""
    refs = parse_refs(intent.args)
    tickets = {
        t.id: t for t in (await db.execute(select(Ticket).where(Ticket.id.in_(refs.ids)))).scalars()
    }
    views = []
    for ticket_id in refs.ids:
        ticket = tickets.get(ticket_id)
        if ticket is None:
            continue
        key = format_ticket_key(ticket.id)
        views.append(
            telegram_cards.CardView(
                key=key,
                title=ticket.title,
                status=ticket.status,
                area=ticket.area,
                assignees=_sorted_names(ticket),
                link=f"{batch.base_url}/tickets/{key}",
            )
        )
    return telegram_cards.render_cards(views, budget=settings.TELEGRAM_TEXT_BUDGET)


HANDLERS: dict[str, Handler] = {
    "t": _ticket_card,
}


async def answer(db: AsyncSession, intent: QueryIntent, *, batch: Batch) -> str | None:
    """The answer to one intent, or None when the command has no handler yet."""
    handler = HANDLERS.get(intent.command)
    if handler is None:
        return None
    return await handler(db, intent, batch)
