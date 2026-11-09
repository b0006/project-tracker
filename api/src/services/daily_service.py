"""The async daily (Phase 5.4, D-08..D-12): one read model and one write path for REST and MCP.

A post is one person's Progress / Blocker / Help for one day. The day is always the server's
`now` in `TEAM_TZ` (`team_day`): no caller ever passes a day to a write, so nobody can write a
post for another day, and the actor is always the signed-in user, so nobody can write someone
else's post. `daily_post_tickets` is rewritten from the text on every save, with the `UL-n` keys
found by `report_format.find_ticket_keys` (the one text parser, D-09).

Services flush, adapters commit. This module imports only `core`, `models`, `authz` and
`sqlalchemy` at the top, never another service, so the team read model and the Friday report can
import it without a cycle (RESEARCH Pitfall 7).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import report_format
from ..core.config import settings
from ..core.ticket_keys import format_ticket_key
from ..models import DailyPost, DailyPostTicket, Ticket, User

SECTIONS = ("progress", "blocker", "help")
MAX_SECTION = 2000
HISTORY_DEFAULT_DAYS = 14
HISTORY_MAX_DAYS = 31

_SECTION_ORDER = {name: i for i, name in enumerate(SECTIONS)}


def _tz() -> ZoneInfo:
    return ZoneInfo(settings.TEAM_TZ)


def _at(now: datetime | None) -> datetime:
    return now if now is not None else datetime.now(UTC)


def team_day(now: datetime | None = None) -> date:
    """The `TEAM_TZ` calendar day of `now` (default: the server's now)."""
    return _at(now).astimezone(_tz()).date()


# ── Views ────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class DailyUserView:
    id: int
    username: str
    name: str
    avatar_color: str | None


@dataclass(frozen=True)
class PostTicketView:
    id: int
    key: str
    title: str
    status: str
    section: str


@dataclass(frozen=True)
class PostView:
    id: int | None  # None only in a preview of a post that does not exist yet
    user: DailyUserView
    day: date
    progress: str
    blocker: str
    help: str
    revision: int | None  # None only in a preview of a post that does not exist yet
    posted_at: datetime  # the first save
    updated_at: datetime  # the last save
    tickets: tuple[PostTicketView, ...]


@dataclass(frozen=True)
class MyDailyView:
    day: date
    tz: str
    revision: int | None  # today's post's revision, None while there is none
    post: PostView | None


def _user_view(user: User) -> DailyUserView:
    return DailyUserView(
        id=user.id, username=user.username, name=user.name, avatar_color=user.avatar_color
    )


# ── Reads ────────────────────────────────────────────────────────────────────


async def _own_row(db: AsyncSession, user_id: int, day: date) -> DailyPost | None:
    return (
        await db.execute(
            select(DailyPost).where(DailyPost.user_id == user_id, DailyPost.day == day)
        )
    ).scalar_one_or_none()


def _ordered(tickets: list[PostTicketView]) -> tuple[PostTicketView, ...]:
    """Section order (Progress, Blocker, Help), then ticket id."""
    return tuple(sorted(tickets, key=lambda t: (_SECTION_ORDER[t.section], t.id)))


async def _post_tickets(
    db: AsyncSession, post_ids: Sequence[int]
) -> dict[int, tuple[PostTicketView, ...]]:
    """Each post's linked tickets, one join (a deleted ticket's rows are gone by CASCADE)."""
    if not post_ids:
        return {}
    rows = (
        await db.execute(
            select(
                DailyPostTicket.post_id,
                DailyPostTicket.section,
                Ticket.id,
                Ticket.title,
                Ticket.status,
            )
            .join(Ticket, Ticket.id == DailyPostTicket.ticket_id)
            .where(DailyPostTicket.post_id.in_(post_ids))
        )
    ).all()
    found: dict[int, list[PostTicketView]] = {}
    for post_id, section, ticket_id, title, status in rows:
        found.setdefault(post_id, []).append(
            PostTicketView(
                id=ticket_id,
                key=format_ticket_key(ticket_id),
                title=title,
                status=str(status),
                section=section,
            )
        )
    return {post_id: _ordered(tickets) for post_id, tickets in found.items()}


async def _post_views(db: AsyncSession, rows: Sequence[DailyPost]) -> list[PostView]:
    """The views of `rows` in the given order, users and tickets read in one query each."""
    if not rows:
        return []
    user_ids = {r.user_id for r in rows}
    users = {
        u.id: u for u in (await db.execute(select(User).where(User.id.in_(user_ids)))).scalars()
    }
    tickets = await _post_tickets(db, [r.id for r in rows])
    return [
        PostView(
            id=r.id,
            user=_user_view(users[r.user_id]),
            day=r.day,
            progress=r.progress_md,
            blocker=r.blocker_md,
            help=r.help_md,
            revision=r.revision,
            posted_at=r.created_at,
            updated_at=r.updated_at,
            tickets=tickets.get(r.id, ()),
        )
        for r in rows
    ]


async def my_post(db: AsyncSession, *, actor: User, now: datetime | None = None) -> MyDailyView:
    """Today's own post (or None) with what the form needs: the day, the zone and the revision."""
    day = team_day(now)
    row = await _own_row(db, actor.id, day)
    post = (await _post_views(db, [row]))[0] if row is not None else None
    return MyDailyView(
        day=day,
        tz=settings.TEAM_TZ,
        revision=row.revision if row is not None else None,
        post=post,
    )


# ── Write ────────────────────────────────────────────────────────────────────


def _section_ids(texts: dict[str, str]) -> dict[str, list[int]]:
    return {name: report_format.find_ticket_keys(texts[name]) for name in SECTIONS}


async def save_my_post(
    db: AsyncSession,
    *,
    actor: User,
    progress: str | None,
    blocker: str | None,
    help_: str | None,
    revision: int | None,
    now: datetime | None = None,
    apply: bool = True,
) -> PostView:
    """Create or edit the actor's post for today (`TEAM_TZ`), rewrite its ticket links, flush."""
    at = _at(now)
    day = team_day(at)
    row = await _own_row(db, actor.id, day)
    texts = {"progress": progress or "", "blocker": blocker or "", "help": help_ or ""}
    links = _section_ids(texts)

    if row is None:
        row = DailyPost(
            user_id=actor.id,
            day=day,
            progress_md=texts["progress"],
            blocker_md=texts["blocker"],
            help_md=texts["help"],
            revision=1,
            created_at=at,
            updated_at=at,
        )
        db.add(row)
    else:
        row.progress_md = texts["progress"]
        row.blocker_md = texts["blocker"]
        row.help_md = texts["help"]
        row.revision += 1
        row.updated_at = at
    await db.flush()

    await db.execute(delete(DailyPostTicket).where(DailyPostTicket.post_id == row.id))
    db.add_all(
        DailyPostTicket(post_id=row.id, ticket_id=ticket_id, section=name)
        for name in SECTIONS
        for ticket_id in links[name]
    )
    await db.flush()
    return (await _post_views(db, [row]))[0]
