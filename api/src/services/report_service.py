"""The member's Friday report: draft, edit, submit (D-01..D-10, REP-01, REP-02).

Rules:
- the draft is deterministic and built only from the member's own tracker activity: no LLM, no
  network, no filler. Two builds over the same data are byte-identical; an empty week gives empty
  sections. «Сложности» always starts empty: the member writes it, and BLOCKED tickets are only
  separate hints (D-04);
- "done" is the timestamp of the STATUS_CHANGE event into DONE inside the cycle window
  `[starts_at, ends_at)`, never `updated_at` (D-01). `activity_events.created_at` reads back naive
  UTC and SQLAlchemy binds a datetime by its wall-clock digits, so only UTC values are ever bound
  (`cycle.starts_at` / `ends_at` are `UTCDateTime`); never a `ZoneInfo`-aware value;
- functions only `flush()`; the REST handler or MCP tool owns `commit()`. They call
  `cycle_service.ensure_current`, so every adapter commits, GETs included (ADR 0014);
- a report belongs to its user: another user's report id is 404 `not_found`, never 403, so ids
  cannot be enumerated. Ownership is checked here because MCP has no router;
- every write checks, in this order: ownership (404) → the week is editable (current or previous,
  else 409 `cycle_read_only`) → `revision` (409 `stale_draft`) → validation (422). Writers are
  serialised by BEGIN IMMEDIATE, so the read-check-write on `revision` cannot lose an update;
- one `validate_sections` serves REST and MCP, preview and confirm (D-09);
- `weekly_report_submissions` is insert-only (the database refuses UPDATE and DELETE); a
  resubmission appends version N+1 (D-07, D-08);
- the team report (D-03, D-11, D-12) is lead-only, checked here first (`require_lead`, before the
  cycle is even parsed), because MCP has no router. It is computed on read from the stored
  `rendered_text` of each latest submission, so renames, retitles and later draft edits never
  change it. The tracker never posts it anywhere: the lead copies it by hand.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import report_format
from ..core.config import settings
from ..core.cycle_calendar import first_last_day, next_week, prev_week
from ..core.errors import ConflictError, NotFoundError, UnprocessableError
from ..core.ticket_keys import _MAX_ID, format_ticket_key
from ..models import (
    ActivityEvent,
    Cycle,
    Ticket,
    TicketAssignee,
    User,
    WeeklyReport,
    WeeklyReportSubmission,
)
from . import cycle_service, daily_service, github_service
from .authz import Actor, require_lead

PROBLEMS_HINT = (
    "Опишите своими словами, что мешало или может помешать. Если сложностей нет — напишите «Нет»."
)
SECTION_MAX = 4000
TOTAL_MAX = 10_000
# «Что планируем» order (D-04): status rank, then priority, then id.
STATUS_ORDER = ["IN_PROGRESS", "IN_REVIEW", "BLOCKED", "TODO", "BACKLOG"]
PRIORITY_ORDER = ["URGENT", "HIGH", "MEDIUM", "LOW"]
_NOT_PLANNED = ("DONE", "WONTFIX", "IDEA")


def _at(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError("report_service needs an aware `now`")
    return now.astimezone(UTC)


def _rank(order: list[str], value: str) -> int:
    return order.index(value) if value in order else len(order)


@dataclass(frozen=True)
class GithubHint:
    """A GitHub fact offered next to «Сложности» (D-27): `PR #12 ждёт ревью 3 дня` or
    `PR #14: CI падает`, with the PR's URL. Never written into the text."""

    text: str
    url: str | None


@dataclass
class DraftSections:
    """What `build_draft` derives from activity. `blocked_hints` are (ticket id, one-line title)
    pairs and `github_hints` the member's own PRs stuck in review or failing CI, both shown next
    to «Сложности», never inside it."""

    done: str
    planned: str
    blocked_hints: list[tuple[int, str]] = field(default_factory=list)
    github_hints: list[GithubHint] = field(default_factory=list)


@dataclass
class ReportView:
    """A report as the adapters render it. `report` is None for a week the member never opened."""

    cycle: Cycle
    report: WeeklyReport | None
    week: str  # current | previous | past
    editable: bool
    status: str  # not_started | draft | submitted | edited_after_submit
    problems_hint: str = PROBLEMS_HINT
    blocked_hints: list[tuple[int, str]] = field(default_factory=list)
    github_hints: list[GithubHint] = field(default_factory=list)
    # The member's own Blocker texts from this cycle's dailies (D-15): hints next to «Сложности»,
    # never written into it.
    daily_hints: list[daily_service.DailyHintView] = field(default_factory=list)
    latest_submission: WeeklyReportSubmission | None = None

    @property
    def id(self) -> int | None:
        return self.report.id if self.report is not None else None

    @property
    def done(self) -> str:
        return self.report.done_text if self.report is not None else ""

    @property
    def planned(self) -> str:
        return self.report.planned_text if self.report is not None else ""

    @property
    def problems(self) -> str:
        return self.report.problems_text if self.report is not None else ""

    @property
    def revision(self) -> int:
        return self.report.revision if self.report is not None else 0


@dataclass
class SubmitResult:
    """A preview (`applied=False`, nothing written) or a stored submission. `ticket_refs` are
    (key, title) pairs in first-appearance order."""

    applied: bool
    rendered_text: str
    ticket_refs: list[tuple[str, str]]
    revision: int
    version: int | None = None
    submitted_at: datetime | None = None


# ── Draft (D-04) ─────────────────────────────────────────────────────────────


def _mine(user: User):
    return select(TicketAssignee.ticket_id).where(TicketAssignee.user_id == user.id)


def _moved_into(target: str, cycle: Cycle):
    """Per ticket, the latest STATUS_CHANGE into `target` inside the cycle window, by anyone.
    The caller restricts the tickets to the user's current assignments (`_mine`): who moved the
    ticket never matters, so a reviewer or lead who moves a teammate's ticket does not get it in
    their own report, and a GitHub-driven move still lands for the assignee (RESEARCH A2)."""
    to = ActivityEvent.payload_json["to"].as_string()
    return (
        select(ActivityEvent.ticket_id, func.max(ActivityEvent.created_at).label("at"))
        .where(
            ActivityEvent.kind == "STATUS_CHANGE",
            to == target,
            ActivityEvent.created_at >= cycle.starts_at,  # UTC (UTCDateTime), half-open window
            ActivityEvent.created_at < cycle.ends_at,
        )
        .group_by(ActivityEvent.ticket_id)
        .subquery()
    )


async def _blocked_hints(db: AsyncSession, user: User) -> list[tuple[int, str]]:
    rows = (
        await db.execute(
            select(Ticket.id, Ticket.title, Ticket.priority).where(
                Ticket.id.in_(_mine(user)), Ticket.status == "BLOCKED"
            )
        )
    ).all()
    rows = sorted(rows, key=lambda r: (_rank(PRIORITY_ORDER, r.priority), r.id))
    return [(r.id, report_format.one_line_title(r.title)) for r in rows]


async def _github_hints(db: AsyncSession, user: User, now: datetime) -> list[GithubHint]:
    """The member's own open PRs as hints (D-27), from stored snapshots only: first each ready PR
    waiting for a review for at least `STUCK_AFTER_DAYS` team days (oldest ready first), then each
    PR whose CI fails (by number, then repo)."""
    from .team_query_service import team_date  # local: team_query_service imports this module

    rows = await github_service.authored_open_prs(db, user, today=team_date(now))
    review = [
        GithubHint(
            report_format.REVIEW_WAIT_HINT.format(
                n=r.number, days=report_format.ru_days(r.waiting_days)
            ),
            r.url,
        )
        for r in rows
        if r.waiting_days is not None and r.waiting_days >= settings.STUCK_AFTER_DAYS
    ]
    failing = sorted((r for r in rows if r.ci_state == "failure"), key=lambda r: (r.number, r.repo))
    return review + [
        GithubHint(report_format.CI_FAIL_HINT.format(n=r.number), r.url) for r in failing
    ]


async def _daily_hints(
    db: AsyncSession, user: User, cycle: Cycle
) -> list[daily_service.DailyHintView]:
    """The member's Blocker texts from the dailies of the cycle's seven team days, Monday to
    Sunday (D-15; not the Monday-Friday planning range `first_last_day` shows)."""
    monday, _ = first_last_day(cycle.iso_year, cycle.iso_week)
    return await daily_service.blocker_hints(
        db, user_id=user.id, first_day=monday, last_day=monday + timedelta(days=6)
    )


async def build_draft(
    db: AsyncSession, *, user: User, cycle: Cycle, now: datetime | None = None
) -> DraftSections:
    """«Что сделано» and «Что планируем» for `user` in `cycle`, from activity only (D-04).

    - Сделано: tickets assigned to `user` now and still DONE whose move into DONE falls in the
      window, by that move's time then id; then tickets assigned to `user` now and still
      IN_REVIEW that moved into IN_REVIEW in the window (by anyone), suffixed ` (на ревью)`.
      A DONE line ends with its driving, non-revert merged PRs, ` (PR #12, #14)`, read from the
      stored snapshots (no GitHub call at draft time, D-27).
      A ticket reopened after its DONE move is not done (RESEARCH A4).
    - Планируем: tickets assigned to `user`, not DONE / WONTFIX / IDEA, in the active cycle or
      the week after it (relative to the active cycle at build time, also for a previous-week
      report), minus everything in Сделано, by `STATUS_ORDER`, `PRIORITY_ORDER`, id.
    - BLOCKED assigned tickets come back as `blocked_hints`, and the member's own PRs stuck in
      review or failing CI as `github_hints` (as of `now`), never as text.

    Read-only: the caller has run `cycle_service.ensure_current`.
    """
    done_ev = _moved_into("DONE", cycle)
    done_rows = (
        await db.execute(
            select(Ticket.id, Ticket.title)
            .join(done_ev, done_ev.c.ticket_id == Ticket.id)
            .where(Ticket.id.in_(_mine(user)), Ticket.status == "DONE")
            .order_by(done_ev.c.at, Ticket.id)
        )
    ).all()
    review_ev = _moved_into("IN_REVIEW", cycle)
    review_rows = (
        await db.execute(
            select(Ticket.id, Ticket.title)
            .join(review_ev, review_ev.c.ticket_id == Ticket.id)
            .where(Ticket.id.in_(_mine(user)), Ticket.status == "IN_REVIEW")
            .order_by(review_ev.c.at, Ticket.id)
        )
    ).all()
    merged = await github_service.merged_prs_for(db, [r.id for r in done_rows])
    done_lines = [
        report_format.draft_line(r.id, r.title, report_format.pr_suffix(merged.get(r.id, [])))
        for r in done_rows
    ]
    done_lines += [
        report_format.draft_line(r.id, r.title, report_format.IN_REVIEW_SUFFIX) for r in review_rows
    ]
    taken = {r.id for r in done_rows} | {r.id for r in review_rows}

    cycle_ids: list[int] = []
    active = await cycle_service._active(db)
    if active is not None:
        cycle_ids.append(active.id)
        following = await cycle_service._find(db, *next_week(active.iso_year, active.iso_week))
        if following is not None:
            cycle_ids.append(following.id)
    planned_rows = (
        (
            await db.execute(
                select(Ticket.id, Ticket.title, Ticket.status, Ticket.priority).where(
                    Ticket.id.in_(_mine(user)),
                    Ticket.status.notin_(_NOT_PLANNED),
                    Ticket.cycle_id.in_(cycle_ids),
                )
            )
        ).all()
        if cycle_ids
        else []
    )
    planned_rows = sorted(
        (r for r in planned_rows if r.id not in taken),
        key=lambda r: (_rank(STATUS_ORDER, r.status), _rank(PRIORITY_ORDER, r.priority), r.id),
    )
    return DraftSections(
        done="\n".join(done_lines),
        planned="\n".join(report_format.draft_line(r.id, r.title) for r in planned_rows),
        blocked_hints=await _blocked_hints(db, user),
        github_hints=await _github_hints(db, user, _at(now)),
    )


# ── Validation (D-09) ────────────────────────────────────────────────────────


async def validate_sections(
    db: AsyncSession, *, done: str, planned: str, problems: str
) -> list[tuple[str, str]]:
    """The one submit check for every surface, preview and confirm: lengths (422
    `report_too_long`), then a non-empty «Сложности» (422 `problems_required`), then every `UL-n`
    key names an existing ticket (422 `unknown_ticket_keys`, the keys listed once each in
    first-appearance order). Returns the referenced (key, title) pairs in that order."""
    sections = (done, planned, problems)
    if any(len(s) > SECTION_MAX for s in sections) or sum(map(len, sections)) > TOTAL_MAX:
        raise UnprocessableError(
            "report_too_long",
            f"Each section can be at most {SECTION_MAX} characters, and the report at most "
            f"{TOTAL_MAX}.",
        )
    if not problems.strip():
        raise UnprocessableError(
            "problems_required",
            "Write «Сложности» in your own words. If nothing got in the way, write «Нет».",
        )
    ids = report_format.find_ticket_keys(done, planned, problems)
    queryable = [i for i in ids if 1 <= i <= _MAX_ID]  # larger ids can never exist
    titles: dict[int, str] = {}
    if queryable:
        titles = dict(
            (await db.execute(select(Ticket.id, Ticket.title).where(Ticket.id.in_(queryable))))
            .tuples()
            .all()
        )
    unknown = [format_ticket_key(i) for i in ids if i not in titles]
    if unknown:
        raise UnprocessableError(
            "unknown_ticket_keys",
            f"Unknown ticket keys: {', '.join(unknown)}.",
            extra={"keys": unknown},
        )
    return [(format_ticket_key(i), titles[i]) for i in ids]


# ── Rows, status, views ──────────────────────────────────────────────────────


async def _get_own_row(db: AsyncSession, user: User, cycle: Cycle) -> WeeklyReport | None:
    return (
        await db.execute(
            select(WeeklyReport).where(
                WeeklyReport.user_id == user.id, WeeklyReport.cycle_id == cycle.id
            )
        )
    ).scalar_one_or_none()


async def _latest_submission(db: AsyncSession, report_id: int) -> WeeklyReportSubmission | None:
    return (
        await db.execute(
            select(WeeklyReportSubmission)
            .where(WeeklyReportSubmission.report_id == report_id)
            .order_by(WeeklyReportSubmission.version.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


def _status_of(report: WeeklyReport | None, latest: WeeklyReportSubmission | None) -> str:
    """D-08: compare the draft texts with the latest snapshot."""
    if report is None:
        return "not_started"
    if latest is None:
        return "draft"
    same = (
        latest.done_text == report.done_text
        and latest.planned_text == report.planned_text
        and latest.problems_text == report.problems_text
    )
    return "submitted" if same else "edited_after_submit"


@dataclass
class ReportSummary:
    """A member's report status for one cycle, with the draft's timestamps (None before the
    member opened it). Read only: building it never creates a draft (D-18)."""

    status: str
    updated_at: datetime | None
    submitted_at: datetime | None


async def report_summary(db: AsyncSession, *, user: User, cycle: Cycle) -> ReportSummary:
    """`report_status` plus `updated_at` / `submitted_at`, for My work (D-18)."""
    report = await _get_own_row(db, user, cycle)
    latest = await _latest_submission(db, report.id) if report is not None else None
    return ReportSummary(
        status=_status_of(report, latest),
        updated_at=report.updated_at if report is not None else None,
        submitted_at=report.submitted_at if report is not None else None,
    )


async def report_status(db: AsyncSession, *, user: User, cycle: Cycle) -> str:
    """`not_started | draft | submitted | edited_after_submit` for `user` in `cycle` (D-08, D-18)."""
    return (await report_summary(db, user=user, cycle=cycle)).status


async def _view(
    db: AsyncSession,
    *,
    user: User,
    cycle: Cycle,
    report: WeeklyReport | None,
    week: str,
    now: datetime,
) -> ReportView:
    editable = week in ("current", "previous")
    latest = await _latest_submission(db, report.id) if report is not None else None
    return ReportView(
        cycle=cycle,
        report=report,
        week=week,
        editable=editable,
        status=_status_of(report, latest),
        blocked_hints=await _blocked_hints(db, user) if editable else [],
        github_hints=await _github_hints(db, user, now) if editable else [],
        daily_hints=await _daily_hints(db, user, cycle) if editable else [],
        latest_submission=latest,
    )


async def _week_of(db: AsyncSession, report: WeeklyReport, now: datetime) -> tuple[Cycle, str]:
    """The report's cycle and where it sits now (`current`, `previous` or `past`)."""
    active = await cycle_service.ensure_current(db, now)
    cycle = await db.get(Cycle, report.cycle_id)
    assert cycle is not None
    if cycle.id == active.id:
        return cycle, "current"
    if (cycle.iso_year, cycle.iso_week) == prev_week(active.iso_year, active.iso_week):
        return cycle, "previous"
    return cycle, "past"


async def _create_row(db: AsyncSession, *, user: User, cycle: Cycle, now: datetime) -> WeeklyReport:
    sections = await build_draft(db, user=user, cycle=cycle, now=now)
    report = WeeklyReport(
        user_id=user.id,
        cycle_id=cycle.id,
        done_text=sections.done,
        planned_text=sections.planned,
        problems_text="",
        revision=1,
        generated_at=now,
        updated_at=now,
    )
    db.add(report)
    await db.flush()
    return report


async def _regenerate(db: AsyncSession, *, user: User, report: WeeklyReport, cycle: Cycle, now):
    sections = await build_draft(db, user=user, cycle=cycle, now=now)
    report.done_text = sections.done
    report.planned_text = sections.planned
    report.problems_text = ""
    report.revision += 1
    report.generated_at = now
    report.updated_at = now
    await db.flush()


# ── Open (D-02, D-05) ────────────────────────────────────────────────────────


async def open_report(
    db: AsyncSession, *, actor: User, cycle_ref: str = "current", now: datetime | None = None
) -> ReportView:
    """My report for `cycle_ref` (`current | previous | 2026-W45`). The current and the previous
    week are editable: the draft row is created from `build_draft` on first open. Any older week
    is read-only and never written: its row's texts and latest submission, if there are any."""
    now = _at(now)
    cycle, week = await cycle_service.resolve_report_cycle(db, cycle_ref, now)
    report = await _get_own_row(db, actor, cycle)
    if report is None and week != "past":
        report = await _create_row(db, user=actor, cycle=cycle, now=now)
    return await _view(db, user=actor, cycle=cycle, report=report, week=week, now=now)


async def draft_for(
    db: AsyncSession,
    *,
    actor: User,
    cycle_ref: str = "current",
    regenerate: bool = False,
    revision: int | None = None,
    now: datetime | None = None,
) -> ReportView:
    """The MCP draft: like `open_report`, but a past week is 409 `cycle_read_only` and
    `regenerate=True` rebuilds an existing draft (like `regenerate_report`). A regenerate needs
    the caller's `revision` (409 `stale_draft` when the draft changed since), because it clears
    «Сложности»; the adapter refuses a missing one."""
    if regenerate and revision is None:
        raise UnprocessableError(
            "invalid_input", "Pass `revision` (from the draft) to regenerate it."
        )
    now = _at(now)
    cycle, week = await cycle_service.resolve_report_cycle(db, cycle_ref, now)
    if week == "past":
        raise ConflictError("cycle_read_only", "Past cycles can't be changed.")
    report = await _get_own_row(db, actor, cycle)
    if report is None:
        report = await _create_row(db, user=actor, cycle=cycle, now=now)
    elif regenerate:
        assert revision is not None
        _check_revision(report, revision)
        await _regenerate(db, user=actor, report=report, cycle=cycle, now=now)
    return await _view(db, user=actor, cycle=cycle, report=report, week=week, now=now)


# ── Writes: save, regenerate, submit (D-06..D-10) ────────────────────────────


async def _load_own(db: AsyncSession, actor: User, report_id: int) -> WeeklyReport:
    report = await db.get(WeeklyReport, report_id)
    if report is None or report.user_id != actor.id:
        raise NotFoundError("not_found", "Report not found.")
    return report


async def _ensure_editable(db: AsyncSession, report: WeeklyReport, now: datetime):
    cycle, week = await _week_of(db, report, now)
    if week == "past":
        raise ConflictError("cycle_read_only", "Past cycles can't be changed.")
    return cycle, week


def _check_revision(report: WeeklyReport, revision: int) -> None:
    if revision != report.revision:
        raise ConflictError(
            "stale_draft", "This draft changed somewhere else. Reload it to get the latest version."
        )


async def save_report(
    db: AsyncSession,
    *,
    actor: User,
    report_id: int,
    done: str,
    planned: str,
    problems: str,
    revision: int,
    now: datetime | None = None,
) -> ReportView:
    """Autosave: write the three sections and bump `revision` (D-06). No content validation:
    a draft may be anything while it is edited; submit validates."""
    now = _at(now)
    report = await _load_own(db, actor, report_id)
    cycle, week = await _ensure_editable(db, report, now)
    _check_revision(report, revision)
    report.done_text = done
    report.planned_text = planned
    report.problems_text = problems
    report.revision += 1
    report.updated_at = now
    await db.flush()
    return await _view(db, user=actor, cycle=cycle, report=report, week=week, now=now)


async def regenerate_report(
    db: AsyncSession,
    *,
    actor: User,
    report_id: int,
    revision: int,
    now: datetime | None = None,
) -> ReportView:
    """Rebuild «Сделано» and «Планируем» from activity, clear «Сложности», bump `revision`
    (D-05). Checks `revision` like every write, so a regenerate confirmed against an older
    version never discards an edit saved elsewhere. Stored submissions are never touched."""
    now = _at(now)
    report = await _load_own(db, actor, report_id)
    cycle, week = await _ensure_editable(db, report, now)
    _check_revision(report, revision)
    await _regenerate(db, user=actor, report=report, cycle=cycle, now=now)
    return await _view(db, user=actor, cycle=cycle, report=report, week=week, now=now)


async def submit_report(
    db: AsyncSession,
    *,
    actor: User,
    report_id: int,
    done: str,
    planned: str,
    problems: str,
    revision: int,
    confirm: bool,
    now: datetime | None = None,
) -> SubmitResult:
    """Preview (`confirm=False`: validated, nothing written) or submit: save the three sections
    and append the next snapshot version in the same transaction (D-07, D-10). The snapshot keeps
    the rendered member block and every referenced key with its title at submit time; the new
    `revision` comes back so the next autosave is not stale."""
    now = _at(now)
    report = await _load_own(db, actor, report_id)
    await _ensure_editable(db, report, now)
    _check_revision(report, revision)
    refs = await validate_sections(db, done=done, planned=planned, problems=problems)
    rendered = report_format.render_member_block(
        actor.name, actor.username, done, planned, problems
    )
    if not confirm:
        return SubmitResult(
            applied=False, rendered_text=rendered, ticket_refs=refs, revision=report.revision
        )

    report.done_text = done
    report.planned_text = planned
    report.problems_text = problems
    last = (
        await db.execute(
            select(func.max(WeeklyReportSubmission.version)).where(
                WeeklyReportSubmission.report_id == report.id
            )
        )
    ).scalar_one_or_none()
    version = (last or 0) + 1  # the unique (report_id, version) constraint is the backstop
    db.add(
        WeeklyReportSubmission(
            report_id=report.id,
            user_id=actor.id,
            cycle_id=report.cycle_id,
            version=version,
            done_text=done,
            planned_text=planned,
            problems_text=problems,
            rendered_text=rendered,
            ticket_refs_json=[{"key": key, "title": title} for key, title in refs],
            submitted_at=now,
            submitted_by=actor.id,
        )
    )
    report.submitted_at = now
    report.revision += 1
    report.updated_at = now
    await db.flush()
    return SubmitResult(
        applied=True,
        rendered_text=rendered,
        ticket_refs=refs,
        revision=report.revision,
        version=version,
        submitted_at=now,
    )


# ── Team report (lead only; D-03, D-05, D-11, D-12) ──────────────────────────


@dataclass
class MissingRow:
    """A roster member with no submission for the cycle, and whether a draft row exists."""

    user: User
    has_draft: bool


@dataclass
class TeamReport:
    """`submitted` / `expected` count active members only; leads are in `team_text` but never in
    the count or the missing list (D-03, D-11)."""

    cycle: Cycle
    week: str  # current | previous | past
    editable: bool
    submitted: int
    expected: int
    missing: list[MissingRow]
    team_text: str
    # The structured text (A9): `team_text` is `render_team_text(header, blocks)`, and the
    # Telegram splitter takes these two, never a re-parse of `team_text`.
    header: str = ""
    blocks: list[str] = field(default_factory=list)


def _roster_order(user: User) -> tuple[str, int]:
    return (user.name.casefold(), user.id)


async def active_roster(db: AsyncSession, role: str) -> list[User]:
    """The report roster for `role`: the team report, `create_missing_drafts`, and also the
    worker's reminder jobs (`worker.jobs.friday_drafts` and `daily_reminder`). The built-in
    GitHub account (role `member`) is never in it (D-18, filtered in SQL, so no caller checks
    `is_system` again): it is not expected, not missing, never drafted and never reminded."""
    rows = (
        (
            await db.execute(
                select(User).where(
                    User.role == role, User.is_active.is_(True), User.is_system.is_(False)
                )
            )
        )
        .scalars()
        .all()
    )
    return sorted(rows, key=_roster_order)


async def team_report(
    db: AsyncSession, *, actor: Actor, cycle_ref: str = "current", now: datetime | None = None
) -> TeamReport:
    """The lead's Friday view of `cycle_ref` (`current | previous | 2026-W45`): how many roster
    members (active `member` users) submitted, who is missing and whether they have a draft, and
    the channel text. The text is the header, then each member's latest stored `rendered_text`
    in roster order (name case-insensitive, then id), then the leads' in the same order; `""`
    when nobody submitted. Deactivated users are in neither the lists nor the text. Read-only:
    it never creates a cycle or a report row."""
    require_lead(actor)
    now = _at(now)
    cycle, week = await cycle_service.resolve_report_cycle(db, cycle_ref, now)
    roster = await active_roster(db, "member")
    leads = await active_roster(db, "lead")

    latest: dict[int, WeeklyReportSubmission] = {}
    for sub in (
        await db.execute(
            select(WeeklyReportSubmission).where(WeeklyReportSubmission.cycle_id == cycle.id)
        )
    ).scalars():
        held = latest.get(sub.user_id)
        if held is None or sub.version > held.version:
            latest[sub.user_id] = sub
    with_draft = set(
        (await db.execute(select(WeeklyReport.user_id).where(WeeklyReport.cycle_id == cycle.id)))
        .scalars()
        .all()
    )

    missing = [
        MissingRow(user=u, has_draft=u.id in with_draft) for u in roster if u.id not in latest
    ]
    blocks = [latest[u.id].rendered_text for u in roster + leads if u.id in latest]
    first_day, last_day = first_last_day(cycle.iso_year, cycle.iso_week)
    header = report_format.team_header(cycle.key, first_day, last_day)
    team_text = report_format.render_team_text(header, blocks)
    return TeamReport(
        cycle=cycle,
        week=week,
        editable=week in ("current", "previous"),
        submitted=len(roster) - len(missing),
        expected=len(roster),
        missing=missing,
        team_text=team_text,
        header=header,
        blocks=blocks,
    )


async def create_missing_drafts(
    db: AsyncSession, *, actor: Actor, cycle_ref: str = "current", now: datetime | None = None
) -> int:
    """Lead only (D-05 "Generate drafts"): create the draft, from `build_draft`, for every active
    roster member who has no report row for `cycle_ref` (`current` or `previous`; an older week
    is 409 `cycle_read_only`). An existing draft is never touched, so calling it twice creates
    nothing the second time. Leads open their own. Returns how many drafts were created.

    Phase 4's Friday job will call this same function as `SYSTEM`, which `require_lead` already
    lets through."""
    require_lead(actor)
    now = _at(now)
    cycle, week = await cycle_service.resolve_report_cycle(db, cycle_ref, now)
    if week == "past":
        raise ConflictError("cycle_read_only", "Past cycles can't be changed.")
    with_draft = set(
        (await db.execute(select(WeeklyReport.user_id).where(WeeklyReport.cycle_id == cycle.id)))
        .scalars()
        .all()
    )
    created = 0
    for user in await active_roster(db, "member"):
        if user.id in with_draft:
            continue
        await _create_row(db, user=user, cycle=cycle, now=now)
        created += 1
    await db.flush()
    return created
