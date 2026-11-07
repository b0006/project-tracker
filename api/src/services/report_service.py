"""The member's Friday report: draft, edit, submit (D-01..D-10, REP-01, REP-02).

Rules:
- the draft is deterministic and built only from the member's own tracker activity: no LLM, no
  network, no filler. Two builds over the same data are byte-identical; an empty week gives empty
  sections. «Сложности» always starts empty: the member writes it (D-04);
- "done" is the timestamp of the STATUS_CHANGE event into DONE inside the cycle window
  `[starts_at, ends_at)`, never `updated_at` (D-01). `activity_events.created_at` reads back naive
  UTC and SQLAlchemy binds a datetime by its wall-clock digits, so only UTC values are ever bound
  (`cycle.starts_at` / `ends_at` are `UTCDateTime`); never a `ZoneInfo`-aware value;
- functions only `flush()`; the REST handler or MCP tool owns `commit()`. They call
  `cycle_service.ensure_current`, so every adapter commits, GETs included (ADR 0014);
- a report belongs to its user: another user's report id is 404 `not_found`, never 403, so ids
  cannot be enumerated. Ownership is checked here because MCP has no router;
- `weekly_report_submissions` is insert-only (the database refuses UPDATE and DELETE); a
  resubmission appends version N+1.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import report_format
from ..core.errors import ConflictError, NotFoundError
from ..models import (
    ActivityEvent,
    Cycle,
    Ticket,
    TicketAssignee,
    User,
    WeeklyReport,
    WeeklyReportSubmission,
)
from . import cycle_service

PROBLEMS_HINT = (
    "Опишите своими словами, что мешало или может помешать. Если сложностей нет — напишите «Нет»."
)


def _at(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError("report_service needs an aware `now`")
    return now.astimezone(UTC)


@dataclass
class DraftSections:
    """What `build_draft` derives from activity. `blocked_hints` are (ticket id, title) pairs shown
    next to «Сложности», never inside it."""

    done: str
    planned: str
    blocked_hints: list[tuple[int, str]] = field(default_factory=list)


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
    """A preview (`applied=False`, nothing written) or a stored submission."""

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
    """Per ticket, the latest STATUS_CHANGE into `target` inside the cycle window."""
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


async def build_draft(db: AsyncSession, *, user: User, cycle: Cycle) -> DraftSections:
    """«Что сделано» and «Что планируем» for `user` in `cycle`, from activity only."""
    done_ev = _moved_into("DONE", cycle)
    done_rows = (
        await db.execute(
            select(Ticket.id, Ticket.title)
            .join(done_ev, done_ev.c.ticket_id == Ticket.id)
            .where(Ticket.id.in_(_mine(user)), Ticket.status == "DONE")
            .order_by(done_ev.c.at, Ticket.id)
        )
    ).all()
    done_lines = [report_format.draft_line(tid, title) for tid, title in done_rows]
    return DraftSections(done="\n".join(done_lines), planned="", blocked_hints=[])


# ── Open, submit ─────────────────────────────────────────────────────────────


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


async def _view(
    db: AsyncSession, *, cycle: Cycle, report: WeeklyReport | None, week: str, editable: bool
) -> ReportView:
    latest = await _latest_submission(db, report.id) if report is not None else None
    return ReportView(
        cycle=cycle,
        report=report,
        week=week,
        editable=editable,
        status=_status_of(report, latest),
        latest_submission=latest,
    )


async def _create_row(db: AsyncSession, *, user: User, cycle: Cycle, now: datetime) -> WeeklyReport:
    sections = await build_draft(db, user=user, cycle=cycle)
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


async def open_report(
    db: AsyncSession, *, actor: User, cycle_ref: str = "current", now: datetime | None = None
) -> ReportView:
    """My report for the current week, created from `build_draft` on first open (D-05)."""
    now = _at(now)
    cycle = await cycle_service.ensure_current(db, now)
    report = await _get_own_row(db, actor, cycle)
    if report is None:
        report = await _create_row(db, user=actor, cycle=cycle, now=now)
    return await _view(db, cycle=cycle, report=report, week="current", editable=True)


async def _load_own(db: AsyncSession, actor: User, report_id: int) -> WeeklyReport:
    report = await db.get(WeeklyReport, report_id)
    if report is None or report.user_id != actor.id:
        raise NotFoundError("not_found", "Report not found.")
    return report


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
    """Preview (`confirm=False`: nothing is written) or submit: save the three sections and
    append the next snapshot version in the same transaction (D-07, D-10)."""
    now = _at(now)
    report = await _load_own(db, actor, report_id)
    if revision != report.revision:
        raise ConflictError(
            "stale_draft", "This draft changed somewhere else. Reload it to get the latest version."
        )
    rendered = report_format.render_member_block(
        actor.name, actor.username, done, planned, problems
    )
    if not confirm:
        return SubmitResult(
            applied=False, rendered_text=rendered, ticket_refs=[], revision=report.revision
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
    version = (last or 0) + 1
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
            ticket_refs_json=[],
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
        ticket_refs=[],
        revision=report.revision,
        version=version,
        submitted_at=now,
    )
