"""The read side of the bot's query commands (Phase 10, ADR 0028, D-04, D-05, D-08, D-10, D-11).

The worker's poll records `telegram_service.QueryIntent`s in its transaction; after that commit
`worker/telegram_queries.py` opens one short session per batch and asks this module for the
answers. Everything here reads through the existing read models (`cycle_service`,
`daily_service`, `dependency_service`, `github_service`, `meeting_service`, `roadmap_service`,
`search_service`, `team_query_service`, `tz_service`), so the bot says what the Team, Cycles,
Daily, Meetings, Roadmap, ТЗ, My work and ticket pages say. It only flushes, never commits, never writes a tracker row (no `log_event`, no
`notify_user`, no `ticket_service` call) and never imports the Telegram client. The team chat has
no actor: no visibility rule is ever given `SYSTEM` (its meetings come from
`meeting_service.team_upcoming`, team meetings only, D-23), and no handler reads a call link.

- `open_batch(db, now=...)`: the per-batch context (the cached bot name, the link base and a memo
  for one `team_status` per batch).
- `still_allowed(db, intent)`: the intake gate checked again in the answers' session (Pitfall 6):
  the team chat still bound and working, or the private chat still linked to an active,
  non-system user; and the asking user, when the intent names one, still that chat's owner.
- `answer(db, intent, batch=...)`: the plain-text answer of one intent; `HANDLERS` covers every
  command of `bot_commands.QUERY_COMMANDS` (a test locks it).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import timezones
from ..core.bot_commands import parse_refs
from ..core.config import settings
from ..core.enums import CLOSED_STATUSES
from ..core.errors import NotFoundError, UnprocessableError
from ..core.meeting_time import describe_for, format_when, zone_label
from ..core.phase_nums import normalise_num
from ..core.ticket_keys import format_ticket_key
from ..integrations import telegram_cards
from ..models import Ticket, User
from ..schemas.github import PrSummary
from . import (
    cycle_service,
    daily_service,
    dependency_service,
    github_service,
    meeting_service,
    roadmap_service,
    search_service,
    team_query_service,
    telegram_service,
    tz_service,
)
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


DOT = telegram_cards.DOT

Handler = Callable[[AsyncSession, QueryIntent, Batch], Awaitable[str | None]]


def _sorted_names(ticket: Ticket) -> tuple[str, ...]:
    return tuple(sorted((u.name for u in ticket.assignees), key=str.casefold))


async def _ticket_card(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/t UL-12 [UL-13 [UL-14]]` (D-10): one card per found ticket, from the read models the
    ticket page uses; a missing ticket is a "not found" line, a malformed ref or none at all the
    usage line. Never the body or the comments."""
    refs = parse_refs(intent.args)
    if refs.malformed or not refs.ids:
        return telegram_cards.USAGE_T
    # The Team page's stuck list first: it runs `ensure_current`, so a week the worker has not
    # closed yet is carried over before the cycle info is read (the answers' session ran it too).
    stuck = {row.key: row for row in (await batch.team_status(db)).stuck}
    found = list((await db.execute(select(Ticket).where(Ticket.id.in_(refs.ids)))).scalars())
    tickets = {t.id: t for t in found}
    cycles = await cycle_service.ticket_cycle_info(db, found)
    prs = await github_service.pr_summaries(db, tickets)
    phases = await roadmap_service.phase_index(db) if any(t.phase_id for t in found) else {}
    views: list[telegram_cards.CardView] = []
    notes: list[str] = []
    for ticket_id in refs.ids:
        key = format_ticket_key(ticket_id)
        ticket = tickets.get(ticket_id)
        if ticket is None:
            notes.append(telegram_cards.not_found(key))
            continue
        block = await dependency_service.ticket_block(db, ticket_id)
        cycle = cycles.get(ticket_id)
        phase = phases.get(ticket.phase_id) if ticket.phase_id is not None else None
        pr = prs.get(ticket_id)
        row = stuck.get(key)
        views.append(
            telegram_cards.CardView(
                key=key,
                title=ticket.title,
                status=ticket.status,
                area=ticket.area,
                assignees=_sorted_names(ticket),
                link=f"{batch.base_url}/tickets/{key}",
                size=telegram_cards.size_of(ticket.label_list),
                phase_num=phase.num if phase is not None else None,
                week_key=cycle.cycle_key if cycle is not None else None,
                carry_count=cycle.carry_count if cycle is not None else 0,
                closed=ticket.status in CLOSED_STATUSES,
                ready=block.ready,
                waiting=tuple((n.key, n.status) for n in block.needs if not n.closed),
                blocks_open=sum(1 for b in block.blocks if not b.closed),
                pr=_pr_line(pr),
                stuck_days=row.stuck_days if row is not None and "age" in row.reasons else None,
                stuck_blocker=row is not None and "daily_blocker" in row.reasons,
            )
        )
    if refs.more:
        notes.append(telegram_cards.MORE_REFS)
    return telegram_cards.render_cards(
        views, notes=tuple(notes), budget=settings.TELEGRAM_TEXT_BUDGET
    )


def _pr_line(pr: PrSummary | None) -> telegram_cards.PrLine | None:
    if pr is None:
        return None
    return telegram_cards.PrLine(state=pr.state, review=pr.review, ci=pr.ci, count=pr.count)


def _ref(row: team_query_service.TicketRow) -> telegram_cards.TicketRef:
    return telegram_cards.TicketRef(key=row.key, title=row.title, status=row.status)


async def _who(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/who` (D-11): the Team page's people in its order, each with their current, in-review and
    blocked tickets, or free with the suggested next ticket. Never the WIP numbers."""
    status = await batch.team_status(db)
    people = [
        telegram_cards.PersonLine(
            name=row.user.name,
            current=tuple(_ref(t) for t in row.current),
            in_review=tuple(_ref(t) for t in row.in_review),
            blocked=tuple(_ref(t) for t in row.blocked),
            free=row.free,
            next=_ref(row.suggested_next) if row.suggested_next is not None else None,
        )
        for row in status.people
    ]
    return telegram_cards.render_who(
        status.cycle.key,
        people,
        link=f"{batch.base_url}/team",
        budget=settings.TELEGRAM_TEXT_BUDGET,
    )


def _names_of(users: list[User]) -> tuple[str, ...]:
    return tuple(sorted((u.name for u in users), key=str.casefold))


async def _stuck(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/stuck` (D-11): the Team page's stuck list, with the age and the daily blocker reasons."""
    status = await batch.team_status(db)
    lines = []
    for row in status.stuck:
        blocker = row.daily_blocker if "daily_blocker" in row.reasons else None
        lines.append(
            telegram_cards.StuckLine(
                ref=telegram_cards.TicketRef(key=row.key, title=row.title, status=row.status),
                days=row.stuck_days if "age" in row.reasons else None,
                blocker_by=blocker.user_name if blocker is not None else None,
                blocker_day=blocker.day.isoformat() if blocker is not None else None,
                assignees=_names_of(row.assignees),
            )
        )
    return telegram_cards.render_stuck(
        lines, link=f"{batch.base_url}/team", budget=settings.TELEGRAM_TEXT_BUDGET
    )


async def _review(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/review` (D-11): the review queue against its limit and the PRs waiting for a review."""
    status = await batch.team_status(db)
    queue = status.wip.review
    view = telegram_cards.ReviewView(
        count=queue.count,
        limit=queue.limit,
        full=queue.full,
        over=queue.over,
        prs=tuple(
            telegram_cards.PrRow(
                keys=pr.ticket_keys,
                title=pr.title,
                author=pr.author.name or pr.author.login,
                review=pr.review_state,
                ci=pr.ci_state,
            )
            for pr in status.prs_waiting_review
        ),
    )
    return telegram_cards.render_review(
        view, link=f"{batch.base_url}/team", budget=settings.TELEGRAM_TEXT_BUDGET
    )


async def _daily(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/daily` (D-04): today in TEAM_TZ. Only the names, whether each posted, and the Blocker
    texts leave this function: never a post's Progress or Help."""
    day = await daily_service.day_view(db, day=None, now=batch.now)
    view = telegram_cards.DailyView(
        day=day.day.isoformat(),
        posted=day.posted,
        expected=day.expected,
        missing=tuple(p.user.name for p in day.people if p.post is None),
        blockers=tuple(
            (p.user.name, p.post.blocker)
            for p in day.people
            if p.post is not None and p.post.blocker.strip()
        ),
    )
    return telegram_cards.render_daily(
        view, link=f"{batch.base_url}/daily", budget=settings.TELEGRAM_TEXT_BUDGET
    )


def _ticket_ref(ticket: Ticket) -> telegram_cards.TicketRef:
    return telegram_cards.TicketRef(
        key=format_ticket_key(ticket.id), title=ticket.title, status=ticket.status
    )


async def _week(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/week` (D-11): the Cycles page's current week, its progress and its open tickets by
    status."""
    detail = await cycle_service.cycle_detail(db, "current", batch.now)
    progress = await team_query_service.cycle_progress(db, detail.view.cycle)
    groups = tuple(
        (
            status,
            tuple(
                telegram_cards.WeekRow(ref=_ticket_ref(t), assignees=_sorted_names(t))
                for t in detail.tickets
                if t.status == status
            ),
        )
        for status in telegram_cards.WEEK_GROUPS
    )
    view = telegram_cards.WeekView(
        key=progress.key, done=progress.done, total=progress.total, groups=groups
    )
    return telegram_cards.render_week(
        view, link=f"{batch.base_url}/cycles", budget=settings.TELEGRAM_TEXT_BUDGET
    )


async def _free(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/free` (D-11): the week's unassigned open tickets, ready first, then by id. Read-only:
    nothing is taken."""
    cycle, tickets = await cycle_service.cycle_unassigned(db, "current", batch.now)
    deps = await dependency_service.row_summaries(db, [t.id for t in tickets])
    tickets = sorted(tickets, key=lambda t: (not deps[t.id].ready, t.id))
    rows = [
        telegram_cards.FreeRow(
            ref=_ticket_ref(t),
            size=telegram_cards.size_of(t.label_list),
            ready=deps[t.id].ready,
            blocked_by=tuple(deps[t.id].blocked_by),
        )
        for t in tickets
    ]
    return telegram_cards.render_free(
        cycle.key, rows, link=f"{batch.base_url}/cycles", budget=settings.TELEGRAM_TEXT_BUDGET
    )


async def _blocked(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/blocked` (D-11): the week's BLOCKED tickets, then its other open tickets that are not
    ready (readiness from `row_summaries`, as the Cycles page's Readiness column)."""
    detail = await cycle_service.cycle_detail(db, "current", batch.now)
    open_tickets = [t for t in detail.tickets if t.status not in CLOSED_STATUSES]
    deps = await dependency_service.row_summaries(db, [t.id for t in open_tickets])
    blocked: list[telegram_cards.BlockedRow] = []
    waiting: list[telegram_cards.BlockedRow] = []
    for t in open_tickets:
        row = telegram_cards.BlockedRow(
            ref=_ticket_ref(t),
            assignees=_sorted_names(t),
            blocked_by=tuple(deps[t.id].blocked_by),
        )
        if t.status == "BLOCKED":
            blocked.append(row)
        elif not deps[t.id].ready:
            waiting.append(row)
    view = telegram_cards.BlockedView(
        week_key=detail.view.cycle.key, blocked=tuple(blocked), waiting=tuple(waiting)
    )
    return telegram_cards.render_blocked(
        view, link=f"{batch.base_url}/cycles", budget=settings.TELEGRAM_TEXT_BUDGET
    )


async def _me(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/me` (D-11): the asking linked user's My work. The week's tickets by status and the PRs
    waiting for their review everywhere; their unread mentions (key and title only, never the
    comment) and the Friday report status only in their private chat, never in front of the
    team. An unlinked sender in the team chat gets one fixed line."""
    user = await db.get(User, intent.user_id) if intent.user_id is not None else None
    if user is None:
        return telegram_cards.LINK_TO_USE_ME
    work = await team_query_service.my_work(db, actor=user, now=batch.now)
    private = intent.scope == "private"
    view = telegram_cards.MeView(
        name=user.name,
        week_key=work.cycle.key,
        groups=tuple((g.status, tuple(_ref(t) for t in g.tickets)) for g in work.this_week),
        reviews=tuple(
            telegram_cards.PrRow(
                keys=pr.ticket_keys,
                title=pr.title,
                author=pr.author.name or pr.author.login,
                review=pr.review_state,
                ci=pr.ci_state,
            )
            for pr in work.reviews
        ),
        mentions=tuple(
            telegram_cards.TicketRef(key=m.ticket_key, title=m.title, status="")
            for m in work.waiting_on_you
        )
        if private
        else None,
        report=work.report.status if private else None,
    )
    return telegram_cards.render_me(
        view, link=f"{batch.base_url}/", budget=settings.TELEGRAM_TEXT_BUDGET
    )


# The occurrences a meetings list shows: skipped and cancelled ones are not coming calls.
_LISTED_MEETINGS = frozenset({"scheduled", "moved"})


async def _meetings(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/meetings` (D-11, D-23): the next 7 days, at most 10 occurrences, never a call link.
    Both paths pass every occurrence of the window to the renderer, which caps the list and
    says how many more there are (D-08; review WR-04).

    The team chat reads `meeting_service.team_upcoming` (team meetings only, in TEAM_TZ): the
    group has no actor and never gets `visible_clause(SYSTEM)`, so a 1:1 never reaches it, even
    when its attendee asks. A linked private chat reads `list_occurrences` as its owner (what
    their Meetings page shows), worded in their zone with the organizer's time when it differs."""
    link = f"{batch.base_url}/meetings"
    days = telegram_cards.MEETINGS_DAYS
    rows: list[telegram_cards.MeetingRow]
    if intent.scope == "team":
        zone = settings.TEAM_TZ
        rows = [
            telegram_cards.MeetingRow(
                when=f"{format_when(o.start, zone, now=batch.now)} {zone_label(zone, o.start)}",
                title=o.title,
            )
            for o in await meeting_service.team_upcoming(db, now=batch.now, days=days, limit=None)
        ]
        header = f"Team meetings{DOT}next {days} days"
    else:
        user = await db.get(User, intent.user_id) if intent.user_id is not None else None
        if user is None:
            return None
        zone = timezones.effective(user.timezone)[0]
        views = await meeting_service.list_occurrences(
            db,
            actor=user,
            from_raw=batch.now.isoformat(timespec="seconds"),
            to_raw=(batch.now + timedelta(days=days)).isoformat(timespec="seconds"),
            now=batch.now,
        )
        listed = [v for v in views if v.status in _LISTED_MEETINGS]
        rows = [
            telegram_cards.MeetingRow(
                when=describe_for(v.start, zone, v.tz, now=batch.now), title=v.title
            )
            for v in listed
        ]
        header = f"Your meetings{DOT}next {days} days"
    return telegram_cards.render_meetings(
        rows, header=header, link=link, budget=settings.TELEGRAM_TEXT_BUDGET
    )


async def _phase(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/phase 9` (D-11): the phase page's facts. Only a number `normalise_num` accepted is ever
    echoed (digits and dots); anything else answers the fixed usage line."""
    if len(intent.args) != 1:
        return telegram_cards.USAGE_PHASE
    try:
        num = normalise_num(intent.args[0])
    except UnprocessableError:
        return telegram_cards.USAGE_PHASE
    try:
        detail = await roadmap_service.detail(db, num)
    except NotFoundError:
        return telegram_cards.phase_not_found(num)
    phase = detail.phase
    graph = await dependency_service.phase_graph(db, tickets=detail.tickets)
    open_rows = [t for t in graph.tickets if t.status not in CLOSED_STATUSES]
    ready = sum(1 for t in open_rows if t.readiness.ready)
    card = telegram_cards.PhaseCard(
        num=phase.num,
        title=phase.title,
        status=phase.status,
        done=phase.progress.done,
        total=phase.progress.total,
        ready=ready,
        blocked=len(open_rows) - ready,
        depends_on=tuple(link.num for link in phase.depends_on),
        blocks=tuple(link.num for link in phase.blocks),
        link=f"{batch.base_url}/roadmap/{phase.num}",
    )
    return telegram_cards.render_phase(card)


async def _roadmap(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/roadmap` (D-11): the roadmap page's open numbered phases; never the backlog."""
    phases = (await roadmap_service.overview(db)).open
    rows = [
        telegram_cards.RoadmapRow(
            num=p.num,
            title=p.title,
            status=p.status,
            done=p.progress.done,
            total=p.progress.total,
        )
        for p in phases
    ]
    return telegram_cards.render_roadmap(
        rows,
        open_count=len(phases),
        link=f"{batch.base_url}/roadmap",
        budget=settings.TELEGRAM_TEXT_BUDGET,
    )


async def _tz(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/tz` (D-11): the ТЗ page's coverage of the required items."""
    view = await tz_service.overview(db, scope="required")
    return telegram_cards.render_tz(
        view.overall.done_pct,
        view.overall.linked_pct,
        len(view.uncovered),
        link=f"{batch.base_url}/tz",
    )


async def _find(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/find text` (D-11, D-21): tickets only, through `search_service.search_ticket_ids` (an
    exact ref first). Docs are never searched (no docs read path at all), and the query is never
    echoed: a too short or too long one answers the fixed usage line."""
    q = intent.raw.strip()
    if not telegram_cards.FIND_MIN <= len(q) <= telegram_cards.FIND_MAX:
        return telegram_cards.USAGE_FIND
    ids = await search_service.search_ticket_ids(db, q, limit=telegram_cards.FIND_CAP + 1)
    shown = ids[: telegram_cards.FIND_CAP]
    found = (
        {t.id: t for t in (await db.execute(select(Ticket).where(Ticket.id.in_(shown)))).scalars()}
        if shown
        else {}
    )
    rows = []
    for ticket_id in shown:
        ticket = found.get(ticket_id)
        if ticket is None:
            continue
        key = format_ticket_key(ticket_id)
        rows.append(
            telegram_cards.FindRow(
                key=key,
                status=ticket.status,
                title=ticket.title,
                link=f"{batch.base_url}/tickets/{key}",
            )
        )
    return telegram_cards.render_find(
        rows, more=len(ids) > telegram_cards.FIND_CAP, budget=settings.TELEGRAM_TEXT_BUDGET
    )


async def _help(db: AsyncSession, intent: QueryIntent, batch: Batch) -> str | None:
    """`/help` (D-11): the command list for the asking chat."""
    return telegram_cards.help_text(intent.scope, batch.bot_username)


HANDLERS: dict[str, Handler] = {
    "t": _ticket_card,
    "who": _who,
    "me": _me,
    "stuck": _stuck,
    "review": _review,
    "daily": _daily,
    "week": _week,
    "free": _free,
    "blocked": _blocked,
    "meetings": _meetings,
    "phase": _phase,
    "roadmap": _roadmap,
    "tz": _tz,
    "find": _find,
    "help": _help,
}


async def answer(db: AsyncSession, intent: QueryIntent, *, batch: Batch) -> str | None:
    """The answer to one intent (every command in `bot_commands.QUERY_COMMANDS` has a handler),
    or None when a handler has nothing to say."""
    handler = HANDLERS.get(intent.command)
    if handler is None:
        return None
    return await handler(db, intent, batch)
