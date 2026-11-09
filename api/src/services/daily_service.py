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

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import report_format
from ..core.config import settings
from ..core.errors import ConflictError, ForbiddenError, NotFoundError, UnprocessableError
from ..core.ticket_keys import _MAX_ID, format_ticket_key
from ..models import DailyPost, DailyPostTicket, Ticket, User

SECTIONS = ("progress", "blocker", "help")
MAX_SECTION = 2000
HISTORY_DEFAULT_DAYS = 14
HISTORY_MAX_DAYS = 31
# A Friday report hint is the Blocker text on one line, at most this many characters (D-15).
HINT_LIMIT = 200

_SECTION_ORDER = {name: i for i, name in enumerate(SECTIONS)}
# A day in a query string: strictly `YYYY-MM-DD`, ASCII digits (then `date.fromisoformat`).
_DAY_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# The days a query may name. No daily can predate the tracker, and the bounds keep every date
# sum (`before - limit days`, `due_at`'s zone shift) far from `date.min` / `date.max`, so an
# extreme day is 422 `invalid_day`, never an OverflowError (a 500).
MIN_DAY = date(2000, 1, 1)
MAX_DAY = date(9999, 12, 1)
# A user id in a query string: ASCII digits, as many as any id can have.
_ID_RE = re.compile(r"[0-9]{1,9}")


def _tz() -> ZoneInfo:
    return ZoneInfo(settings.TEAM_TZ)


def _at(now: datetime | None) -> datetime:
    return now if now is not None else datetime.now(UTC)


def team_day(now: datetime | None = None) -> date:
    """The `TEAM_TZ` calendar day of `now` (default: the server's now)."""
    return _at(now).astimezone(_tz()).date()


def due_at(day: date) -> datetime:
    """The UTC instant `DAILY_DUE_TIME` falls on `day` in `TEAM_TZ` (D-11)."""
    return datetime.combine(day, settings.daily_due_time, tzinfo=_tz()).astimezone(UTC)


def _on_time(day: date, posted_at: datetime) -> bool:
    """Derived on read, never stored: the first save came before that day's due time. A later
    post is simply not on time; nothing calls it late."""
    return posted_at < due_at(day)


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
    on_time: bool  # the first save came before the day's due time (D-11)
    tickets: tuple[PostTicketView, ...]


@dataclass(frozen=True)
class MyDailyView:
    day: date
    tz: str
    due_at: datetime  # today's DAILY_DUE_TIME in TEAM_TZ, as a UTC instant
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
            on_time=_on_time(r.day, r.created_at),
            tickets=tickets.get(r.id, ()),
        )
        for r in rows
    ]


async def my_post(db: AsyncSession, *, actor: User, now: datetime | None = None) -> MyDailyView:
    """Today's own post (or None) with what the form needs: the day, the zone, the due time and
    the revision."""
    day = team_day(now)
    row = await _own_row(db, actor.id, day)
    post = (await _post_views(db, [row]))[0] if row is not None else None
    return MyDailyView(
        day=day,
        tz=settings.TEAM_TZ,
        due_at=due_at(day),
        revision=row.revision if row is not None else None,
        post=post,
    )


# ── Write ────────────────────────────────────────────────────────────────────


async def _validate(
    db: AsyncSession, texts: dict[str, str]
) -> tuple[dict[str, list[int]], dict[int, tuple[str, str]]]:
    """`validate_post` plus the (title, status) of every ticket the text names."""
    for name in SECTIONS:
        if len(texts[name]) > MAX_SECTION:
            raise UnprocessableError(
                "daily_too_long",
                f"Each section of a daily can have up to {MAX_SECTION} characters ({name}).",
                extra={"field": name},
            )
    if not any(texts[name].strip() for name in SECTIONS):
        raise UnprocessableError("daily_empty", "Write at least one of Progress, Blocker or Help.")
    ids = report_format.find_ticket_keys(*(texts[name] for name in SECTIONS))
    queryable = [i for i in ids if 1 <= i <= _MAX_ID]  # larger ids can never exist
    found: dict[int, tuple[str, str]] = {}
    if queryable:
        rows = await db.execute(
            select(Ticket.id, Ticket.title, Ticket.status).where(Ticket.id.in_(queryable))
        )
        found = {tid: (title, status) for tid, title, status in rows.tuples()}
    unknown = [format_ticket_key(i) for i in ids if i not in found]
    if unknown:
        raise UnprocessableError(
            "unknown_ticket_keys",
            f"Unknown ticket keys: {', '.join(unknown)}.",
            extra={"keys": unknown},
        )
    links = {name: report_format.find_ticket_keys(texts[name]) for name in SECTIONS}
    return links, found


async def validate_post(
    db: AsyncSession, *, progress: str, blocker: str, help_: str
) -> dict[str, list[int]]:
    """The one content check for every surface, preview and save (D-08, D-09): each section at
    most `MAX_SECTION` characters (422 `daily_too_long`, `extra.field`), then at least one
    non-blank section (422 `daily_empty`), then every `UL-n` key names an existing ticket (422
    `unknown_ticket_keys`, the report's contract: the keys once each in first-appearance order,
    a key beyond any possible id reported, never a 500). Returns the ticket ids per section."""
    links, _ = await _validate(db, {"progress": progress, "blocker": blocker, "help": help_})
    return links


def _check_revision(row: DailyPost, revision: int | None) -> None:
    if revision is None:
        raise UnprocessableError("revision_required", "Send the revision you loaded.")
    if revision != row.revision:
        raise ConflictError(
            "stale_daily",
            "Your daily changed somewhere else. Reload it.",
            extra={"revision": row.revision},
        )


# A revision was sent and today has no post. It cannot be today's (there is none), so it is an
# earlier day's (loaded before the team day turned) or a made-up number: one neutral message.
_NOT_TODAYS_REVISION = (
    "That revision is not today's daily (it may be from an earlier day). "
    "Load today's daily, or post without a revision to start it."
)


async def _next_first_revision(db: AsyncSession, user_id: int) -> int:
    """The revision a new day's first post starts at: one above the person's highest revision on
    any of their posts (1 for a first post ever; every post counts, so a post dated after the
    server's today after a `TEAM_TZ` change or a clock step can't collide either, R4 IN-02). Revisions are monotonic per person across days,
    so a revision loaded before midnight can never equal today's post's, and a stale edit from
    an earlier day is 409 `stale_daily`, never a write over today's text (R3 IN-03)."""
    highest = (
        await db.execute(select(func.max(DailyPost.revision)).where(DailyPost.user_id == user_id))
    ).scalar_one_or_none()
    return (highest or 0) + 1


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
    """Create or edit the actor's post for today (`TEAM_TZ`, D-10), rewrite its ticket links and
    flush. A section passed as None keeps today's current text ("" when there is no post).

    Order: the content checks (`validate_post`), then the revision: with no post today the save
    creates it when no revision is sent (one above the person's highest revision, 1 for a first post ever), and a sent one is 409 `stale_daily` with
    `revision: null` and one neutral message; editing needs the loaded revision (422
    `revision_required`, 409 `stale_daily` with the current `revision`). A new day's post
    starts one above the person's highest earlier revision (`_next_first_revision`), so a
    revision from an earlier day never matches today's post.
    `apply=False` runs the content checks and, when a revision is sent, the same stale check
    (a preview may leave the revision out), writes nothing and returns the would-be post with
    today's current revision (None while there is no post), so a caller can preview and then
    confirm with it."""
    if actor.is_system:  # belt and braces: the system user never signs in
        raise ForbiddenError("forbidden", "This account can't post a daily.")
    at = _at(now)
    day = team_day(at)
    row = await _own_row(db, actor.id, day)
    current = {
        "progress": row.progress_md if row is not None else "",
        "blocker": row.blocker_md if row is not None else "",
        "help": row.help_md if row is not None else "",
    }
    given = {"progress": progress, "blocker": blocker, "help": help_}
    texts = {name: given[name] if given[name] is not None else current[name] for name in SECTIONS}
    links, found = await _validate(db, texts)
    if revision is not None:
        # A sent revision is checked in a preview too, so a stale one fails before the person
        # approves the text, not only at the confirm. A preview may leave it out.
        if row is None:
            # It can only name an existing post, and there is none today: usually yesterday's,
            # loaded before the team day turned (D-10). Never copy yesterday's text into today.
            raise ConflictError("stale_daily", _NOT_TODAYS_REVISION, extra={"revision": None})
        _check_revision(row, revision)

    if not apply:
        posted_at = row.created_at if row is not None else at
        return PostView(
            id=row.id if row is not None else None,
            user=_user_view(actor),
            day=day,
            progress=texts["progress"],
            blocker=texts["blocker"],
            help=texts["help"],
            revision=row.revision if row is not None else None,
            posted_at=posted_at,
            updated_at=at,
            on_time=_on_time(day, posted_at),
            tickets=_ordered(
                [
                    PostTicketView(
                        id=tid,
                        key=format_ticket_key(tid),
                        title=found[tid][0],
                        status=found[tid][1],
                        section=name,
                    )
                    for name in SECTIONS
                    for tid in links[name]
                ]
            ),
        )

    if row is None:
        row = DailyPost(
            user_id=actor.id,
            day=day,
            progress_md=texts["progress"],
            blocker_md=texts["blocker"],
            help_md=texts["help"],
            revision=await _next_first_revision(db, actor.id),
            created_at=at,
            updated_at=at,
        )
        db.add(row)
    else:
        _check_revision(row, revision)
        row.progress_md = texts["progress"]
        row.blocker_md = texts["blocker"]
        row.help_md = texts["help"]
        row.revision += 1
        row.updated_at = at
    await db.flush()

    await db.execute(delete(DailyPostTicket).where(DailyPostTicket.post_id == row.id))
    db.add_all(
        DailyPostTicket(post_id=row.id, ticket_id=tid, section=name)
        for name in SECTIONS
        for tid in links[name]
    )
    await db.flush()
    return (await _post_views(db, [row]))[0]


# ── The team's day and a person's history (D-12) ────────────────────────────


@dataclass(frozen=True)
class DayPersonView:
    user: DailyUserView
    post: PostView | None


@dataclass(frozen=True)
class DayView:
    day: date
    today: date
    tz: str
    due_at: datetime
    posted: int  # people in `people` with a post: the one team-level count (no per-person one)
    expected: int  # every active non-system user, members and leads
    people: tuple[DayPersonView, ...]


@dataclass(frozen=True)
class HistoryView:
    user: DailyUserView | None  # None: the whole team's posts
    from_day: date
    to_day: date
    older: bool  # a post exists before `from_day`
    posts: tuple[PostView, ...]


@dataclass(frozen=True)
class PostStatusView:
    """Whether and when one person posted on a day: no text, so the Team view stays light."""

    posted_at: datetime  # the first save
    on_time: bool  # the first save came before the day's due time (D-11)


async def status_for_day(db: AsyncSession, *, day: date) -> dict[int, PostStatusView]:
    """`{user_id: PostStatusView}` for everyone with a post on `day`, in one query on
    `daily_posts`. The caller filters by its own roster (D-12: the Team view's daily line)."""
    rows = (
        await db.execute(
            select(DailyPost.user_id, DailyPost.created_at).where(DailyPost.day == day)
        )
    ).all()
    return {
        user_id: PostStatusView(posted_at=created_at, on_time=_on_time(day, created_at))
        for user_id, created_at in rows
    }


# ── Blockers named in dailies (D-14: they feed the team views' stuck flags) ──

# A ticket in one of these statuses is never flagged, whoever names it.
CLOSED_STATUSES = ("DONE", "WONTFIX")


@dataclass(frozen=True)
class BlockerMention:
    """The newest daily that names a ticket in its Blocker field (D-14). The flag is computed on
    read from `daily_post_tickets`: naming a ticket writes nothing to the ticket."""

    user_id: int
    user_name: str
    day: date  # the post's TEAM_TZ day
    at: datetime  # the post's last save (`updated_at`): the mention time, for ordering


async def blocker_mentions(
    db: AsyncSession, *, today: date, window_days: int
) -> dict[int, BlockerMention]:
    """`{ticket_id: BlockerMention}` for every open ticket (not DONE / WONTFIX) a daily posted
    in the last `window_days` team days (`today` included) names in its Blocker field, by a
    non-system author. Progress and Help mentions never count. When several posts name the same
    ticket, the newest wins: the latest day, then the latest save, then the latest post id. One
    query over the `(ticket_id, section)`-indexed link table."""
    since = today - timedelta(days=window_days - 1)
    rows = (
        await db.execute(
            select(
                DailyPostTicket.ticket_id,
                DailyPost.id,
                DailyPost.user_id,
                User.name,
                DailyPost.day,
                DailyPost.updated_at,
            )
            .join(DailyPost, DailyPost.id == DailyPostTicket.post_id)
            .join(Ticket, Ticket.id == DailyPostTicket.ticket_id)
            .join(User, User.id == DailyPost.user_id)
            .where(
                DailyPostTicket.section == "blocker",
                DailyPost.day >= since,
                DailyPost.day <= today,
                Ticket.status.not_in(CLOSED_STATUSES),
                User.is_system.is_(False),
            )
        )
    ).all()
    newest: dict[int, tuple[tuple[date, datetime, int], BlockerMention]] = {}
    for ticket_id, post_id, user_id, user_name, day, updated_at in rows:
        rank = (day, updated_at, post_id)
        seen = newest.get(ticket_id)
        if seen is None or rank > seen[0]:
            mention = BlockerMention(user_id=user_id, user_name=user_name, day=day, at=updated_at)
            newest[ticket_id] = (rank, mention)
    return {ticket_id: mention for ticket_id, (_, mention) in newest.items()}


# ── Blockers as Friday report hints (D-15: shown next to «Сложности», never written into it) ──


@dataclass(frozen=True)
class DailyHintView:
    """One of the member's own non-blank Blocker texts, on one line, with the `UL-n` keys that
    Blocker named (in ticket id order)."""

    day: date
    text: str
    tickets: list[str]


async def blocker_hints(
    db: AsyncSession, *, user_id: int, first_day: date, last_day: date
) -> list[DailyHintView]:
    """`user_id`'s own posts in the team days `[first_day, last_day]` whose Blocker is not blank,
    oldest day first. Read only: nothing here writes, and the report is never touched."""
    posts = (
        (
            await db.execute(
                select(DailyPost)
                .where(
                    DailyPost.user_id == user_id,
                    DailyPost.day >= first_day,
                    DailyPost.day <= last_day,
                )
                .order_by(DailyPost.day, DailyPost.id)
            )
        )
        .scalars()
        .all()
    )
    posts = [p for p in posts if p.blocker_md.strip()]
    if not posts:
        return []
    links = (
        await db.execute(
            select(DailyPostTicket.post_id, DailyPostTicket.ticket_id)
            .where(
                DailyPostTicket.post_id.in_([p.id for p in posts]),
                DailyPostTicket.section == "blocker",
            )
            .order_by(DailyPostTicket.post_id, DailyPostTicket.ticket_id)
        )
    ).all()
    keys: dict[int, list[str]] = {}
    for post_id, ticket_id in links:
        keys.setdefault(post_id, []).append(format_ticket_key(ticket_id))
    return [
        DailyHintView(
            day=p.day,
            text=report_format.one_line_title(p.blocker_md, limit=HINT_LIMIT),
            tickets=keys.get(p.id, []),
        )
        for p in posts
    ]


def _roster_order(u: User) -> tuple[str, str]:
    """Name order, the team views' roster order (copied, not imported: no service imports)."""
    return (u.name.casefold(), u.username.casefold())


async def _active_users(db: AsyncSession) -> list[User]:
    """The roster: active people, never the built-in GitHub account (filtered by `is_system`)."""
    rows = (
        await db.execute(select(User).where(User.is_active.is_(True), User.is_system.is_(False)))
    ).scalars()
    return sorted(rows, key=_roster_order)


def _parse_day(value: str) -> date:
    """A strict `YYYY-MM-DD` (ASCII digits) that is a real date from `MIN_DAY` to `MAX_DAY`,
    else 422 `invalid_day`."""
    if _DAY_RE.fullmatch(value):
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            pass
        else:
            if MIN_DAY <= parsed <= MAX_DAY:
                return parsed
    raise _invalid_day()


def _invalid_day() -> UnprocessableError:
    return UnprocessableError("invalid_day", "Pick a day up to today, like 2026-11-10.")


async def day_view(db: AsyncSession, *, day: str | None, now: datetime | None = None) -> DayView:
    """Every active non-system user in roster order with their post of `day` (default and
    `today`: the team's today) or None, so who has not posted is visible (D-12). A day after
    today or a malformed one is 422 `invalid_day`."""
    today = team_day(now)
    wanted = today if day is None or day == "today" else _parse_day(day)
    if wanted > today:
        raise _invalid_day()
    people = await _active_users(db)
    rows = (
        (
            await db.execute(
                select(DailyPost).where(
                    DailyPost.day == wanted, DailyPost.user_id.in_([u.id for u in people])
                )
            )
        )
        .scalars()
        .all()
    )
    posts = {p.user.id: p for p in await _post_views(db, rows)}
    return DayView(
        day=wanted,
        today=today,
        tz=settings.TEAM_TZ,
        due_at=due_at(wanted),
        posted=sum(1 for u in people if u.id in posts),
        expected=len(people),
        people=tuple(DayPersonView(user=_user_view(u), post=posts.get(u.id)) for u in people),
    )


async def _history_user(db: AsyncSession, user: str, actor: User) -> User:
    """`me` or the all-digits id of an existing non-system user (a deactivated one too), else
    404 `not_found`."""
    if user == "me":
        return actor
    if not _ID_RE.fullmatch(user):
        raise NotFoundError()
    found = await db.get(User, int(user))
    if found is None or found.is_system:
        raise NotFoundError()
    return found


async def history(
    db: AsyncSession,
    *,
    user: str | None,
    before: str | None,
    limit: int = HISTORY_DEFAULT_DAYS,
    actor: User,
    now: datetime | None = None,
) -> HistoryView:
    """A person's posts (or, without `user`, the team's) in the window `[before - limit days,
    before)`, newest day first and roster order within a day, plus whether older posts exist
    (D-12). `before` defaults to tomorrow (the window ends today); a later or malformed one is 422
    `invalid_day`; `limit` is 1..`HISTORY_MAX_DAYS` days (the route's `Query` bounds enforce
    it; there is no other caller)."""
    tomorrow = team_day(now) + timedelta(days=1)
    end = tomorrow if before is None else _parse_day(before)
    if end > tomorrow:
        raise _invalid_day()
    start = end - timedelta(days=limit)
    who = await _history_user(db, user, actor) if user is not None else None

    scope = [DailyPost.user_id == who.id] if who is not None else []
    rows = (
        (
            await db.execute(
                select(DailyPost).where(DailyPost.day >= start, DailyPost.day < end, *scope)
            )
        )
        .scalars()
        .all()
    )
    older = (
        await db.execute(select(DailyPost.id).where(DailyPost.day < start, *scope).limit(1))
    ).first() is not None
    views = await _post_views(db, rows)
    views.sort(
        key=lambda p: (-p.day.toordinal(), p.user.name.casefold(), p.user.username.casefold())
    )
    return HistoryView(
        user=_user_view(who) if who is not None else None,
        from_day=start,
        to_day=end - timedelta(days=1),
        older=older,
        posts=tuple(views),
    )
