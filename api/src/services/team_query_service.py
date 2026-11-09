"""The team read model (D-13..D-19): who runs what, the week's progress and each person's work.

One service, computed on read, serves REST (`api/v1/team.py`) and MCP (`tools/team.py`,
`tools/tickets.my_work`), so both surfaces return the same data. There is no cache: at 9 users
every call is a handful of grouped queries, never a query per person.

Rules:
- no per-person numbers anywhere (no counts, scores, percentages or rankings, D-14). People are
  ordered by name, then username, never by activity or workload;
- functions only `flush()` (through `cycle_service.ensure_current`); the adapter commits, GETs
  included, or a lazy cycle close is rolled back (ADR 0014);
- every bound is a UTC instant and every naive timestamp read back (`activity_events`,
  `notifications`, `tickets.created_at` are stored without a zone) goes through `_aware()`. Day
  math happens only in `team_date()`, in `TEAM_TZ` (RESEARCH Pattern 1, Pitfall 1).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..core.config import settings
from ..core.cycle_calendar import first_last_day
from ..core.ticket_keys import format_ticket_key
from ..core.wip import PersonWip
from ..models import ActivityEvent, Cycle, DocPage, Notification, Ticket, TicketAssignee, User
from . import (
    cycle_service,
    daily_service,
    docs_service,
    github_service,
    report_service,
    wip_service,
)
from .authz import Actor
from .github_service import TeamPrRow

PRIORITY_ORDER = ["URGENT", "HIGH", "MEDIUM", "LOW"]
# What a person card shows: assigned tickets in these statuses (D-14).
ACTIVE_STATUSES = ("IN_PROGRESS", "IN_REVIEW", "BLOCKED")
# What a free person may be offered (RESEARCH A5): never IDEA, never a closed ticket.
SUGGEST_STATUSES = ("TODO", "BACKLOG")
# My work's "This week" groups, in display order (D-18); IDEA and WONTFIX are not listed.
MY_WORK_GROUPS = ["IN_PROGRESS", "IN_REVIEW", "BLOCKED", "TODO", "BACKLOG", "DONE"]
# "Waiting on you" lists unread mention notifications at most this many days old (edge row 15).
MENTION_WINDOW_DAYS = 14


# ── Time helpers: the only place that turns instants into team days ──────────


def _aware(dt: datetime) -> datetime:
    """A stored timestamp as an aware UTC instant (SQLite hands them back naive)."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def team_date(dt: datetime) -> date:
    """The calendar day of an instant in `TEAM_TZ`: 23:59 and 00:00 Moscow are two days."""
    return _aware(dt).astimezone(ZoneInfo(settings.TEAM_TZ)).date()


def _now(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError("team_query_service needs an aware `now`")
    return now.astimezone(UTC)


def _priority_rank(priority: str) -> int:
    return PRIORITY_ORDER.index(priority) if priority in PRIORITY_ORDER else len(PRIORITY_ORDER)


def _ticket_order(t: Ticket) -> tuple[int, int]:
    """URGENT → LOW, then id: the order inside a person card and of the suggestions."""
    return (_priority_rank(t.priority), t.id)


def _roster_order(u: User) -> tuple[str, str]:
    return (u.name.casefold(), u.username.casefold())


# ── Result shapes ────────────────────────────────────────────────────────────

# `{ticket_id: newest Blocker mention}` from `daily_service.blocker_mentions` (D-14).
Blockers = dict[int, daily_service.BlockerMention]


@dataclass
class TicketRow:
    id: int
    key: str
    title: str
    status: str
    priority: str
    stuck_days: int | None = None  # the age, only when stuck by age (D-15); else None
    # Why the ticket is flagged: "age" (stuck_days set) and/or "daily_blocker" (D-14).
    reasons: list[str] = field(default_factory=list)
    daily_blocker: daily_service.BlockerMention | None = None  # the newest Blocker mention


@dataclass
class CycleRef:
    key: str
    first_day: date
    last_day: date


@dataclass(frozen=True)
class PersonDailyView:
    """Whether the person posted today's daily, and when (D-12). No count, no streak."""

    posted: bool
    posted_at: datetime | None  # the first save, None while not posted
    on_time: bool | None  # before the due time; None while not posted (never "late", D-11)


@dataclass(frozen=True)
class TeamDailyView:
    """Today's daily for the whole team: the one daily count, team level (D-12)."""

    day: date
    tz: str
    due_at: datetime
    posted: int  # people of the roster with a post today
    expected: int  # the roster: active non-system users, members and leads


_NOT_POSTED = PersonDailyView(posted=False, posted_at=None, on_time=None)


@dataclass
class PersonRow:
    user: User
    current: list[TicketRow]
    in_review: list[TicketRow]
    blocked: list[TicketRow]
    last_active_on: date | None
    free: bool
    suggested_next: TicketRow | None
    wip: PersonWip  # their WIP against their limit, the one per-person number (D-05)
    daily: PersonDailyView = _NOT_POSTED  # today's daily posted or not, and when (D-12)
    open_prs: list[TeamPrRow] = field(default_factory=list)  # as author (D-26)


@dataclass
class StuckRow:
    id: int
    key: str
    title: str
    status: str
    stuck_days: int
    assignees: list[User]
    last_status_change_on: date
    last_status_change_at: datetime  # ordering only (oldest first)
    # "age" (stuck_days >= STUCK_AFTER_DAYS) and/or "daily_blocker" (named in a recent daily's
    # Blocker field, D-14). A blocker-only row's stuck_days is its real age, possibly below it.
    reasons: list[str] = field(default_factory=list)
    daily_blocker: daily_service.BlockerMention | None = None  # the newest Blocker mention


@dataclass
class CycleProgress:
    key: str
    first_day: date
    last_day: date
    done: int  # tickets of the cycle in DONE
    total: int  # tickets of the cycle except WONTFIX


@dataclass
class SpecDoc:
    """A non-archived doc page the caller may read that carries the spec label (D-15)."""

    path: str
    title: str
    kind: str  # page | adr
    status: str | None  # the ADR status, None for a plain page


@dataclass
class SpecRow:
    label: str
    closed: int  # DONE or WONTFIX
    total: int
    docs: list[SpecDoc] = field(default_factory=list)  # plain pages first, then ADRs, by path

    @property
    def open(self) -> int:
        return self.total - self.closed


@dataclass
class TeamStatus:
    today: date
    cycle: CycleRef
    people: list[PersonRow]
    stuck: list[StuckRow]
    stuck_after_days: int
    cycle_progress: CycleProgress
    wip: wip_service.TeamWipView  # the effective limits and the review queue (D-05)
    daily: TeamDailyView  # today's daily: posted of expected, the due time (D-12)
    prs_waiting_review: list[TeamPrRow] = field(default_factory=list)  # D-26


def _reasons(ticket_id: int, stuck: dict[int, int], blockers: Blockers) -> list[str]:
    """Why a ticket is flagged, in a fixed order: the age rule first, then the daily blocker."""
    out = ["age"] if ticket_id in stuck else []
    if ticket_id in blockers:
        out.append("daily_blocker")
    return out


def _row(
    t: Ticket, stuck: dict[int, int] | None = None, blockers: Blockers | None = None
) -> TicketRow:
    """A ticket row. `stuck_days` stays the age rule's value or None, so an old client keeps
    rendering it right; a daily blocker only adds to `reasons` and `daily_blocker` (D-14)."""
    stuck = stuck or {}
    blockers = blockers or {}
    return TicketRow(
        id=t.id,
        key=format_ticket_key(t.id),
        title=t.title,
        status=t.status,
        priority=t.priority,
        stuck_days=stuck.get(t.id),
        reasons=_reasons(t.id, stuck, blockers),
        daily_blocker=blockers.get(t.id),
    )


def _cycle_ref(c: Cycle) -> CycleRef:
    first_day, last_day = first_last_day(c.iso_year, c.iso_week)
    return CycleRef(key=c.key, first_day=first_day, last_day=last_day)


# ── Queries ──────────────────────────────────────────────────────────────────


async def _active_users(db: AsyncSession) -> list[User]:
    """The team roster: active people, never the built-in GitHub account (D-18)."""
    rows = (
        (await db.execute(select(User).where(User.is_active.is_(True), User.is_system.is_(False))))
        .scalars()
        .all()
    )
    return sorted(rows, key=_roster_order)


async def _working_tickets(db: AsyncSession) -> list[Ticket]:
    """Every IN_PROGRESS / IN_REVIEW / BLOCKED ticket with its assignees (two statements)."""
    rows = (
        (
            await db.execute(
                select(Ticket)
                .options(selectinload(Ticket.assignees))
                .where(Ticket.status.in_(ACTIVE_STATUSES))
            )
        )
        .scalars()
        .all()
    )
    return sorted(rows, key=_ticket_order)


async def _last_active(db: AsyncSession, user_ids: list[int]) -> dict[int, date]:
    """The TEAM_TZ day of each user's latest event as actor. Comments count: they write
    COMMENT_ADD with the author as actor. System events (actor NULL) never count."""
    if not user_ids:
        return {}
    rows = (
        await db.execute(
            select(ActivityEvent.actor_id, func.max(ActivityEvent.created_at))
            .where(ActivityEvent.actor_id.in_(user_ids))
            .group_by(ActivityEvent.actor_id)
        )
    ).all()
    return {uid: team_date(last) for uid, last in rows if last is not None}


async def _candidates(db: AsyncSession, active: Cycle) -> list[Ticket]:
    """Unassigned TODO / BACKLOG tickets of the active cycle, URGENT → LOW then id (D-14)."""
    rows = (
        (
            await db.execute(
                select(Ticket).where(
                    Ticket.cycle_id == active.id,
                    Ticket.status.in_(SUGGEST_STATUSES),
                    cycle_service._unowned(),
                )
            )
        )
        .scalars()
        .all()
    )
    return sorted(rows, key=_ticket_order)


# ── Stuck tickets (D-15, DASH-03) ────────────────────────────────────────────


async def _last_moves(db: AsyncSession, tickets: list[Ticket]) -> dict[int, datetime]:
    """When each ticket's status last changed (its latest STATUS_CHANGE event), falling back to
    its creation when it never changed (created straight into the status). One grouped query."""
    if not tickets:
        return {}
    rows = (
        await db.execute(
            select(ActivityEvent.ticket_id, func.max(ActivityEvent.created_at))
            .where(
                ActivityEvent.kind == "STATUS_CHANGE",
                ActivityEvent.ticket_id.in_([t.id for t in tickets]),
            )
            .group_by(ActivityEvent.ticket_id)
        )
    ).all()
    moved = {tid: last for tid, last in rows if last is not None}
    return {t.id: _aware(moved.get(t.id) or t.created_at) for t in tickets}


def _stuck_from(last: dict[int, datetime], tickets: list[Ticket], today: date) -> dict[int, int]:
    """`{ticket_id: days}` for the stuck ones. Days are TEAM_TZ calendar days, and the boundary
    is inclusive: a ticket last moved exactly STUCK_AFTER_DAYS days ago is stuck (edge row 16)."""
    out: dict[int, int] = {}
    for t in tickets:
        if t.status not in ACTIVE_STATUSES or t.id not in last:
            continue
        days = (today - team_date(last[t.id])).days
        if days >= settings.STUCK_AFTER_DAYS:
            out[t.id] = days
    return out


async def _stuck_days(
    db: AsyncSession, tickets: list[Ticket], now: datetime | None = None
) -> dict[int, int]:
    """`{ticket_id: stuck_days}` for the stuck tickets among `tickets` (others are absent)."""
    working = [t for t in tickets if t.status in ACTIVE_STATUSES]
    return _stuck_from(await _last_moves(db, working), working, team_date(_now(now)))


async def _blockers(db: AsyncSession, today: date) -> Blockers:
    """The open tickets named in a Blocker field within `DAILY_BLOCKER_WINDOW_DAYS` (D-14): one
    query per view. Computed on read: nothing is written to the tickets."""
    return await daily_service.blocker_mentions(
        db, today=today, window_days=settings.DAILY_BLOCKER_WINDOW_DAYS
    )


async def _tickets_with_assignees(db: AsyncSession, ids: set[int]) -> list[Ticket]:
    """The named tickets with their assignees (two statements; none when `ids` is empty)."""
    if not ids:
        return []
    return list(
        (
            await db.execute(
                select(Ticket).options(selectinload(Ticket.assignees)).where(Ticket.id.in_(ids))
            )
        )
        .scalars()
        .all()
    )


def _stuck_row(
    t: Ticket,
    *,
    days: int,
    moved: datetime,
    stuck: dict[int, int],
    blockers: Blockers,
) -> StuckRow:
    return StuckRow(
        id=t.id,
        key=format_ticket_key(t.id),
        title=t.title,
        status=t.status,
        stuck_days=days,
        assignees=sorted(t.assignees or [], key=_roster_order),
        last_status_change_on=team_date(moved),
        last_status_change_at=moved,
        reasons=_reasons(t.id, stuck, blockers),
        daily_blocker=blockers.get(t.id),
    )


def _stuck_list(
    tickets: list[Ticket],
    last_moves: dict[int, datetime],
    stuck: dict[int, int],
    blockers: Blockers,
    today: date,
) -> list[StuckRow]:
    """The team's stuck list (D-14, D-15): the age-stuck rows exactly as before (oldest status
    change first, then id), then the blocker-only rows (named in a recent daily, not stuck by
    age, any open status) by mention time, oldest first, then id. A blocker-only row's
    `stuck_days` is its real age in team days."""
    by_id = {t.id: t for t in tickets}
    aged = sorted(
        (
            _stuck_row(t, days=stuck[t.id], moved=last_moves[t.id], stuck=stuck, blockers=blockers)
            for t in tickets
            if t.id in stuck
        ),
        key=lambda r: (r.last_status_change_at, r.id),
    )
    named = sorted(
        (tid for tid in blockers if tid not in stuck and tid in by_id),
        key=lambda tid: (blockers[tid].at, tid),
    )
    return aged + [
        _stuck_row(
            by_id[tid],
            days=(today - team_date(last_moves[tid])).days,
            moved=last_moves[tid],
            stuck=stuck,
            blockers=blockers,
        )
        for tid in named
    ]


# ── Cycle and spec progress (D-16, D-17, DASH-04) ────────────────────────────


async def cycle_progress(db: AsyncSession, active: Cycle) -> CycleProgress:
    """Done over total for the active cycle, team level only. An empty week is 0 of 0."""
    rows = (
        await db.execute(
            select(Ticket.status, func.count())
            .where(Ticket.cycle_id == active.id)
            .group_by(Ticket.status)
        )
    ).all()
    counts = dict(rows)
    ref = _cycle_ref(active)
    return CycleProgress(
        key=ref.key,
        first_day=ref.first_day,
        last_day=ref.last_day,
        done=counts.get("DONE", 0),
        total=sum(n for status, n in counts.items() if status != "WONTFIX"),
    )


async def spec_progress(db: AsyncSession, *, actor: Actor) -> list[SpecRow]:
    """Every label with the literal lowercase prefix `spec:` across all tickets (any cycle),
    closed (DONE or WONTFIX) over total, plus the doc pages that carry it (D-15). Labels are
    grouped by their exact stored string, and a ticket counts once per distinct label. Legacy
    rows whose labels are not a JSON array, and non-text items, are skipped (`json_type` /
    `je.type` guards, like `GET /labels`). `substr`, not LIKE: SQLite's LIKE is
    case-insensitive, the board's label filter is exact.

    `docs` per label: the non-archived pages the caller may read (`docs_service.visible_clause`,
    D-19), plain pages first, then ADRs, each by path. A label only pages carry becomes a 0/0
    row, so a member never gets a row for a label only lead-only pages carry. The result is
    per caller; REST and MCP return the same data for the same caller.

    Order: open specs first, most open first, then label; fully closed and 0/0 specs last."""
    je = func.json_each(Ticket.labels).table_valued("value", "type").alias("je")
    pairs = (
        select(Ticket.id.label("tid"), Ticket.status.label("status"), je.c.value.label("label"))
        .select_from(Ticket)
        .join(je, je.c.type == "text")
        .where(
            func.json_type(Ticket.labels) == "array",
            func.substr(je.c.value, 1, 5) == "spec:",
        )
        .distinct()
        .subquery()
    )
    closed = func.sum(case((pairs.c.status.in_(["DONE", "WONTFIX"]), 1), else_=0))
    rows = (
        await db.execute(select(pairs.c.label, func.count(), closed).group_by(pairs.c.label))
    ).all()
    specs = {label: SpecRow(label=label, closed=int(c or 0), total=int(n)) for label, n, c in rows}

    dje = func.json_each(DocPage.spec_labels).table_valued("value", "type").alias("dje")
    doc_rows = (
        await db.execute(
            select(dje.c.value, DocPage.path, DocPage.title, DocPage.kind, DocPage.status)
            .select_from(DocPage)
            .join(dje, dje.c.type == "text")
            .where(
                func.json_type(DocPage.spec_labels) == "array",
                func.substr(dje.c.value, 1, 5) == "spec:",
                DocPage.archived_at.is_(None),
                docs_service.visible_clause(actor),
            )
            .distinct()
            .order_by(dje.c.value, case((DocPage.kind == "adr", 1), else_=0), DocPage.path)
        )
    ).all()
    for label, path, title, kind, status in doc_rows:
        row = specs.setdefault(label, SpecRow(label=label, closed=0, total=0))
        row.docs.append(SpecDoc(path=path, title=title, kind=kind, status=status))
    return sorted(specs.values(), key=lambda r: (r.open == 0, -r.open, r.label))


# ── Team status (D-14, DASH-01, DASH-05) ─────────────────────────────────────


def _person_daily(post: daily_service.PostStatusView | None) -> PersonDailyView:
    if post is None:
        return _NOT_POSTED
    return PersonDailyView(posted=True, posted_at=post.posted_at, on_time=post.on_time)


async def team_status(db: AsyncSession, *, now: datetime | None = None) -> TeamStatus:
    """Who runs what this week: every active user (members and leads) in name order, with their
    in-progress, in-review and blocked tickets, the day they were last active, and, for a free
    person (nothing in progress or in review), a suggested unassigned ticket of the week. Also the
    team-wide stuck list (by age: oldest status change first, then id; then the tickets named
    in a recent daily's Blocker field, oldest mention first, D-14), the week's progress, each
    person's open PRs and the ready PRs waiting for a review (D-26; one query each), and today's
    daily: who posted and when, plus the team's posted of expected (D-12; one query)."""
    now = _now(now)
    active = await cycle_service.ensure_current(db, now)
    users = await _active_users(db)
    working = await _working_tickets(db)
    last_active = await _last_active(db, [u.id for u in users])
    candidates = await _candidates(db, active)
    today = team_date(now)
    blockers = await _blockers(db, today)  # one query (D-14)
    # Named tickets outside the working set (any open status) need their own load; one
    # `_last_moves` serves both, and `_stuck_from` still sees only the working tickets.
    working_ids = {t.id for t in working}
    named = await _tickets_with_assignees(db, set(blockers) - working_ids)
    last_moves = await _last_moves(db, working + named)
    stuck = _stuck_from(last_moves, working, today)
    open_prs = await github_service.open_prs_by_user(db, users)
    wip = await wip_service.snapshot(db, roster=users)  # one snapshot for the whole view
    # One "today" for the whole view: the stuck ages, the blocker window and the daily line
    # all read the same TEAM_TZ day.
    posts = await daily_service.status_for_day(db, day=today)  # one query

    by_user: dict[int, dict[str, list[TicketRow]]] = {
        u.id: {s: [] for s in ACTIVE_STATUSES} for u in users
    }
    for t in working:  # already in card order
        for assignee in t.assignees or []:
            if assignee.id in by_user:
                by_user[assignee.id][t.status].append(_row(t, stuck, blockers))

    people: list[PersonRow] = []
    free_seen = 0
    for u in users:
        groups = by_user[u.id]
        free = not groups["IN_PROGRESS"] and not groups["IN_REVIEW"]
        suggested = None
        if free and candidates:
            # Distinct while enough candidates exist, then repeating from the top (edge row 19).
            suggested = _row(candidates[free_seen % len(candidates)], stuck, blockers)
        if free:
            free_seen += 1
        people.append(
            PersonRow(
                user=u,
                current=groups["IN_PROGRESS"],
                in_review=groups["IN_REVIEW"],
                blocked=groups["BLOCKED"],
                last_active_on=last_active.get(u.id),
                free=free,
                suggested_next=suggested,
                wip=wip_service.person_wip(wip, u.id),
                daily=_person_daily(posts.get(u.id)),
                open_prs=open_prs.get(u.id, []),
            )
        )
    stuck_rows = _stuck_list(working + named, last_moves, stuck, blockers, today)
    return TeamStatus(
        today=today,
        cycle=_cycle_ref(active),
        people=people,
        stuck=stuck_rows,
        stuck_after_days=settings.STUCK_AFTER_DAYS,
        cycle_progress=await cycle_progress(db, active),
        wip=wip_service.team_wip(wip),
        daily=TeamDailyView(
            day=today,
            tz=settings.TEAM_TZ,
            due_at=daily_service.due_at(today),
            posted=sum(1 for u in users if u.id in posts),
            expected=len(users),
        ),
        prs_waiting_review=await github_service.prs_waiting_review(db, today=today),
    )


# ── My work (D-18, DASH-02) ──────────────────────────────────────────────────


@dataclass
class MentionRow:
    notification_id: int
    ticket_id: int
    ticket_key: str
    title: str
    actor: User | None
    excerpt: str
    day: date
    created_at: datetime


@dataclass
class MyWorkGroup:
    status: str
    tickets: list[TicketRow]


@dataclass
class MyReport:
    status: str  # not_started | draft | submitted | edited_after_submit
    cycle_key: str
    updated_at: datetime | None
    submitted_at: datetime | None


@dataclass
class MyWork:
    today: date
    cycle: CycleRef
    this_week: list[MyWorkGroup]
    waiting_on_you: list[MentionRow]
    report: MyReport
    cycle_progress: CycleProgress
    wip: wip_service.MyWipView  # the effective limits, my WIP and the review queue (D-05)
    reviews: list[TeamPrRow] = field(default_factory=list)  # requested of the caller (D-26)


async def _my_cycle_tickets(db: AsyncSession, actor: User, active: Cycle) -> list[Ticket]:
    mine = select(TicketAssignee.ticket_id).where(TicketAssignee.user_id == actor.id)
    rows = (
        (
            await db.execute(
                select(Ticket).where(
                    Ticket.cycle_id == active.id,
                    Ticket.id.in_(mine),
                    Ticket.status.in_(MY_WORK_GROUPS),
                )
            )
        )
        .scalars()
        .all()
    )
    return sorted(rows, key=_ticket_order)


async def _waiting_on(db: AsyncSession, actor: User, now: datetime) -> list[MentionRow]:
    """Unread mention notifications of the last MENTION_WINDOW_DAYS days, newest first. Marking
    one read (`POST /notifications/read`) removes it. The bound is a UTC instant (Pattern 1)."""
    since = now - timedelta(days=MENTION_WINDOW_DAYS)
    rows = (
        await db.execute(
            select(Notification, ActivityEvent, Ticket, User)
            .join(ActivityEvent, ActivityEvent.id == Notification.event_id)
            .join(Ticket, Ticket.id == ActivityEvent.ticket_id)
            .outerjoin(User, User.id == ActivityEvent.actor_id)
            .where(
                Notification.user_id == actor.id,
                Notification.reason == "mention",
                Notification.read_at.is_(None),
                Notification.created_at >= since,
            )
            .order_by(Notification.created_at.desc(), Notification.id.desc())
        )
    ).all()
    out: list[MentionRow] = []
    for note, ev, ticket, who in rows:
        excerpt = (ev.payload_json or {}).get("excerpt")
        out.append(
            MentionRow(
                notification_id=note.id,
                ticket_id=ticket.id,
                ticket_key=format_ticket_key(ticket.id),
                title=ticket.title,
                actor=who,
                excerpt=excerpt if isinstance(excerpt, str) else "",
                day=team_date(note.created_at),
                created_at=_aware(note.created_at),
            )
        )
    return out


async def my_work(db: AsyncSession, *, actor: User, now: datetime | None = None) -> MyWork:
    """The caller's week: their active-cycle tickets grouped by status (with `stuck_days`, and
    `reasons` / `daily_blocker` for the ones named in a recent daily's Blocker field, D-14), the
    unread mentions waiting on them, the open PRs whose review is requested of them (D-26), their
    report status for the week (read only: this never creates a draft) and the week's progress.
    Only the caller's data: there is no user argument."""
    now = _now(now)
    active = await cycle_service.ensure_current(db, now)
    tickets = await _my_cycle_tickets(db, actor, active)
    stuck = await _stuck_days(db, tickets, now)
    blockers = await _blockers(db, team_date(now))  # one query (D-14)
    groups = [
        MyWorkGroup(status=s, tickets=[_row(t, stuck, blockers) for t in tickets if t.status == s])
        for s in MY_WORK_GROUPS
    ]
    summary = await report_service.report_summary(db, user=actor, cycle=active)
    return MyWork(
        today=team_date(now),
        cycle=_cycle_ref(active),
        this_week=[g for g in groups if g.tickets],  # only non-empty groups (UI-SPEC)
        waiting_on_you=await _waiting_on(db, actor, now),
        report=MyReport(
            status=summary.status,
            cycle_key=active.key,
            updated_at=summary.updated_at,
            submitted_at=summary.submitted_at,
        ),
        cycle_progress=await cycle_progress(db, active),
        wip=wip_service.my_wip(await wip_service.snapshot(db), actor.id),
        reviews=await github_service.review_requests_for(db, actor),
    )
