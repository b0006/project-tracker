"""Team read-model shapes (D-13..D-19): team status (people, stuck tickets, cycle progress), spec
progress, my work, and the converters from `team_query_service` results.

REST returns these models and MCP returns their JSON dump (plus its own extra keys), so both
surfaces carry the same fields and values (DASH-06). No person carries a count, score, percentage
or ranking (D-14): a person is their tickets, their last active day and whether they are free.
The one exception is their WIP against their limit, nested under `wip` (Phase 5.4 D-05).
Today's daily is a flag and a time per person (`daily`), the one count team level (D-12).
Stuck is a flag on tickets only (`stuck_days`, `reasons`, `daily_blocker`), never on a person
(D-15, D-14). Phase 4 fills the PR
slots from stored `ticket_git_links` snapshots (D-26): a person's `open_prs`, the team's
`prs_waiting_review` and My work's `reviews` are lists of `TeamPr` rows on work; still no
person carries a PR count, a merged tally, a review time or an order by PR activity.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel

from .github import TeamPr
from .report import ReportCycleInfo
from .wip import MyWip, PersonWipState, TeamWip, my_wip, person_wip_state, team_wip

if TYPE_CHECKING:
    from ..services.daily_service import BlockerMention
    from ..services.github_service import TeamPrRow
    from ..services.team_query_service import (
        CycleProgress as CycleProgressRow,
    )
    from ..services.team_query_service import (
        CycleRef,
        MyWork,
        PersonDailyView,
        PersonRow,
        SpecRow,
        StuckRow,
        TeamDailyView,
        TeamStatus,
        TicketRow,
    )
    from ..services.team_query_service import (
        MentionRow as MentionRowData,
    )


# Why a ticket is flagged (D-14): stuck by age and/or named in a recent daily's Blocker field.
StuckReason = Literal["age", "daily_blocker"]


class DailyBlockerRef(BaseModel):
    """The newest daily that names the ticket in its Blocker field (D-14): who, and which
    TEAM_TZ day. Advisory and computed on read; it expires after `DAILY_BLOCKER_WINDOW_DAYS`."""

    user_id: int
    user_name: str
    day: date


class TeamTicket(BaseModel):
    """A ticket row on a person card or in My work. `stuck_days` is set only when the ticket is
    stuck by age. `reasons` says why it is flagged: `age` and/or `daily_blocker` (named in a
    recent daily's Blocker field, then `daily_blocker` names who and when; D-14)."""

    key: str
    id: int
    title: str
    status: str
    priority: str
    stuck_days: int | None
    reasons: list[StuckReason] = []
    daily_blocker: DailyBlockerRef | None = None


class PersonDaily(BaseModel):
    """Whether the person posted today's daily and when (D-12). `on_time`: the first save came
    before the due time; null while not posted. There is no late flag and no count (D-11)."""

    posted: bool
    posted_at: datetime | None
    on_time: bool | None


class TeamDaily(BaseModel):
    """Today's daily for the team: the one daily count, team level (D-12). `expected` is the
    roster (active non-system users, members and leads), `posted` those of them with a post."""

    day: date  # the TEAM_TZ day
    tz: str
    due_at: datetime  # DAILY_DUE_TIME on `day` in `tz`, as a UTC instant
    posted: int
    expected: int


class TeamPerson(BaseModel):
    id: int
    username: str
    name: str
    avatar_color: str | None
    current: list[TeamTicket]
    in_review: list[TeamTicket]
    blocked: list[TeamTicket]
    last_active_on: date | None  # TEAM_TZ day of the latest own activity; None = no activity yet
    free: bool  # nothing in progress and nothing in review
    suggested_next: TeamTicket | None
    open_prs: list[TeamPr] = []  # their open ready and draft PRs as author (D-26)
    wip: PersonWipState  # the one per-person number, nested: IN_PROGRESS + BLOCKED (D-05)
    daily: PersonDaily  # today's daily posted or not, and when (D-12)


class TeamAssignee(BaseModel):
    username: str
    name: str


class StuckTicket(BaseModel):
    """A stuck ticket. `reasons` says why: `age` (no status change for `stuck_days` >=
    `stuck_after_days` team days) and/or `daily_blocker` (named in a recent daily's Blocker
    field, D-14). A `daily_blocker`-only row's `stuck_days` is its real age, maybe below the
    threshold: switch on `reasons`, not on `stuck_days`."""

    key: str
    id: int
    title: str
    status: str
    assignees: list[TeamAssignee]
    stuck_days: int
    last_status_change_on: date  # TEAM_TZ day of the latest status change (or the creation)
    reasons: list[StuckReason] = []
    daily_blocker: DailyBlockerRef | None = None


class CycleProgress(BaseModel):
    """The active cycle's done over total (every ticket except WONTFIX). Team level only."""

    key: str
    first_day: date
    last_day: date
    done: int
    total: int


class TeamStatusResponse(BaseModel):
    today: date  # TEAM_TZ date, so the UI can say "Active today" without browser time-zone math
    cycle: ReportCycleInfo
    people: list[TeamPerson]
    stuck: list[StuckTicket]
    stuck_after_days: int
    prs_waiting_review: list[TeamPr] = []  # ready, review_required, oldest ready first
    cycle_progress: CycleProgress
    wip: TeamWip  # the effective limits and the team's review queue (D-05)
    daily: TeamDaily  # today's daily: posted of expected (D-12)


class SpecDocRef(BaseModel):
    """A doc page that carries the spec label (D-15); only pages the caller may read."""

    path: str
    title: str
    kind: str  # page | adr
    status: str | None = None  # the ADR status, null for a plain page


class SpecProgressRow(BaseModel):
    label: str
    closed: int  # DONE or WONTFIX
    total: int  # 0 when only doc pages carry the label
    docs: list[SpecDocRef] = []  # plain pages first, then ADRs, each by path


class SpecProgressResponse(BaseModel):
    """Open specs first (most open first), then label; fully closed specs last."""

    items: list[SpecProgressRow]


class MentionActor(BaseModel):
    username: str
    name: str


class MentionRow(BaseModel):
    """An unread mention of the caller (at most 14 days old). `excerpt` is the comment's first
    120 characters; `day` is its TEAM_TZ date."""

    notification_id: int
    ticket_id: int
    ticket_key: str
    title: str
    actor: MentionActor | None
    excerpt: str
    day: date
    created_at: datetime


class MyReportStatus(BaseModel):
    status: str  # not_started | draft | submitted | edited_after_submit
    cycle_key: str
    updated_at: datetime | None
    submitted_at: datetime | None


class MyWorkGroup(BaseModel):
    status: str
    tickets: list[TeamTicket]


class MyWorkResponse(BaseModel):
    """The caller's week. `this_week` lists only non-empty groups, in the order IN_PROGRESS,
    IN_REVIEW, BLOCKED, TODO, BACKLOG, DONE."""

    today: date
    cycle: ReportCycleInfo
    this_week: list[MyWorkGroup]
    waiting_on_you: list[MentionRow]
    reviews: list[TeamPr] = []  # open PRs where the caller is a requested reviewer
    report: MyReportStatus
    cycle_progress: CycleProgress
    wip: MyWip  # the effective limits, my WIP and the team's review queue (D-05)


# ── Converters (the service returns dataclasses; REST and MCP share these) ───


def daily_blocker_ref(m: BlockerMention | None) -> DailyBlockerRef | None:
    if m is None:
        return None
    return DailyBlockerRef(user_id=m.user_id, user_name=m.user_name, day=m.day)


def team_ticket(row: TicketRow) -> TeamTicket:
    return TeamTicket(
        key=row.key,
        id=row.id,
        title=row.title,
        status=row.status,
        priority=row.priority,
        stuck_days=row.stuck_days,
        reasons=list(row.reasons),
        daily_blocker=daily_blocker_ref(row.daily_blocker),
    )


def team_pr(row: TeamPrRow) -> TeamPr:
    return TeamPr(
        repo=row.repo,
        repo_name=row.repo_name,
        number=row.number,
        title=row.title,
        url=row.url,
        state=row.state,
        review_state=row.review_state,
        ci_state=row.ci_state,
        head_ref=row.head_ref,
        ticket_keys=list(row.ticket_keys),
        author=row.author,
        waiting_days=row.waiting_days,
        requested_on=row.requested_on,
        updated_at=row.updated_at,
    )


def team_cycle(ref: CycleRef) -> ReportCycleInfo:
    return ReportCycleInfo(key=ref.key, first_day=ref.first_day, last_day=ref.last_day)


def person_daily(d: PersonDailyView) -> PersonDaily:
    return PersonDaily(posted=d.posted, posted_at=d.posted_at, on_time=d.on_time)


def team_daily(d: TeamDailyView) -> TeamDaily:
    return TeamDaily(day=d.day, tz=d.tz, due_at=d.due_at, posted=d.posted, expected=d.expected)


def team_person(p: PersonRow) -> TeamPerson:
    return TeamPerson(
        id=p.user.id,
        username=p.user.username,
        name=p.user.name,
        avatar_color=p.user.avatar_color,
        current=[team_ticket(t) for t in p.current],
        in_review=[team_ticket(t) for t in p.in_review],
        blocked=[team_ticket(t) for t in p.blocked],
        last_active_on=p.last_active_on,
        free=p.free,
        suggested_next=team_ticket(p.suggested_next) if p.suggested_next else None,
        open_prs=[team_pr(r) for r in p.open_prs],
        wip=person_wip_state(p.wip),
        daily=person_daily(p.daily),
    )


def stuck_ticket(row: StuckRow) -> StuckTicket:
    return StuckTicket(
        key=row.key,
        id=row.id,
        title=row.title,
        status=row.status,
        assignees=[TeamAssignee(username=u.username, name=u.name) for u in row.assignees],
        stuck_days=row.stuck_days,
        last_status_change_on=row.last_status_change_on,
        reasons=list(row.reasons),
        daily_blocker=daily_blocker_ref(row.daily_blocker),
    )


def cycle_progress(p: CycleProgressRow) -> CycleProgress:
    return CycleProgress(
        key=p.key, first_day=p.first_day, last_day=p.last_day, done=p.done, total=p.total
    )


def team_status_response(ts: TeamStatus) -> TeamStatusResponse:
    return TeamStatusResponse(
        today=ts.today,
        cycle=team_cycle(ts.cycle),
        people=[team_person(p) for p in ts.people],
        stuck=[stuck_ticket(r) for r in ts.stuck],
        stuck_after_days=ts.stuck_after_days,
        prs_waiting_review=[team_pr(r) for r in ts.prs_waiting_review],
        cycle_progress=cycle_progress(ts.cycle_progress),
        wip=team_wip(ts.wip),
        daily=team_daily(ts.daily),
    )


def spec_progress_response(rows: list[SpecRow]) -> SpecProgressResponse:
    return SpecProgressResponse(
        items=[
            SpecProgressRow(
                label=r.label,
                closed=r.closed,
                total=r.total,
                docs=[
                    SpecDocRef(path=d.path, title=d.title, kind=d.kind, status=d.status)
                    for d in r.docs
                ],
            )
            for r in rows
        ]
    )


def mention_row(r: MentionRowData) -> MentionRow:
    return MentionRow(
        notification_id=r.notification_id,
        ticket_id=r.ticket_id,
        ticket_key=r.ticket_key,
        title=r.title,
        actor=MentionActor(username=r.actor.username, name=r.actor.name) if r.actor else None,
        excerpt=r.excerpt,
        day=r.day,
        created_at=r.created_at,
    )


def my_work_response(w: MyWork) -> MyWorkResponse:
    return MyWorkResponse(
        today=w.today,
        cycle=team_cycle(w.cycle),
        this_week=[
            MyWorkGroup(status=g.status, tickets=[team_ticket(t) for t in g.tickets])
            for g in w.this_week
        ],
        waiting_on_you=[mention_row(r) for r in w.waiting_on_you],
        reviews=[team_pr(r) for r in w.reviews],
        report=MyReportStatus(
            status=w.report.status,
            cycle_key=w.report.cycle_key,
            updated_at=w.report.updated_at,
            submitted_at=w.report.submitted_at,
        ),
        cycle_progress=cycle_progress(w.cycle_progress),
        wip=my_wip(w.wip),
    )
