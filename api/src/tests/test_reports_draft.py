"""`report_service.build_draft` (REP-01, D-01, D-04): the draft follows every rule.

Every ticket change goes through `ticket_service` / `cycle_service` (never hand-written events),
each at a pinned instant (ADR 0013). Week 2026-W46 runs 2026-11-08 21:00 UTC → 2026-11-15
21:00 UTC (Monday 00:00 → Monday 00:00 Moscow time).
"""

from __future__ import annotations

from datetime import UTC, datetime

import time_machine

from src.core.db import SessionLocal
from src.models import Cycle, Ticket, User
from src.services import cycle_service, report_service, ticket_service
from src.services.authz import SYSTEM

from .conftest import _make_sub_lead

W46_START = datetime(2026, 11, 8, 21, tzinfo=UTC)
W46_LAST_SECOND = datetime(2026, 11, 15, 20, 59, 59, tzinfo=UTC)
W47_START = datetime(2026, 11, 15, 21, tzinfo=UTC)
SUNDAY_W45 = datetime(2026, 11, 8, 12, tzinfo=UTC)
TUESDAY_W46 = datetime(2026, 11, 10, 9, tzinfo=UTC)
WEDNESDAY_W46 = datetime(2026, 11, 11, 9, tzinfo=UTC)
FRIDAY_W46 = datetime(2026, 11, 13, 12, tzinfo=UTC)
TUESDAY_W47 = datetime(2026, 11, 17, 9, tzinfo=UTC)


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _new(
    reporter: User,
    title: str,
    *,
    at: datetime,
    assignees: list[int],
    status: str = "TODO",
    priority: str = "MEDIUM",
    cycle: str | None = None,
) -> int:
    """Create a ticket at `at`; `cycle` ("current" | "next") also plans it into that week."""
    with _travel(at):
        async with SessionLocal() as db:
            t = await ticket_service.create_ticket(
                db,
                actor=reporter,
                title=title,
                body_md="",
                area="BACKEND",
                status=status,
                priority=priority,
                type="TASK",
                assignees=assignees,
                labels=[],
                due_date=None,
            )
            if cycle is not None:
                target = await cycle_service.resolve_cycle(db, cycle)
                await cycle_service.add_ticket(
                    db, actor=SYSTEM, cycle=target, ticket=t, reason="plan"
                )
            await db.commit()
            return t.id


async def _move(actor: User, ticket_id: int, status: str, at: datetime) -> None:
    with _travel(at):
        async with SessionLocal() as db:
            ticket = await db.get(Ticket, ticket_id)
            assert ticket is not None
            await ticket_service.update_ticket(
                db, actor=actor, ticket=ticket, patch={"status": status}
            )
            await db.commit()


async def _cycle(at: datetime) -> Cycle:
    """The active cycle at `at` (closing due weeks, like any request would)."""
    with _travel(at):
        async with SessionLocal() as db:
            cycle = await cycle_service.ensure_current(db)
            await db.commit()
            return cycle


async def _draft(user: User, cycle: Cycle, at: datetime) -> report_service.DraftSections:
    with _travel(at):
        async with SessionLocal() as db:
            return await report_service.build_draft(db, user=user, cycle=cycle)


async def test_done_window_is_half_open_in_utc(alice):
    w46 = await _cycle(TUESDAY_W46)
    last = await _new(alice, "Last second", at=TUESDAY_W46, assignees=[alice.id])
    next_week = await _new(alice, "Next week", at=TUESDAY_W46, assignees=[alice.id])
    await _move(alice, last, "DONE", W46_LAST_SECOND)
    await _move(alice, next_week, "DONE", W47_START)

    # A move at exactly starts_at belongs to the week that starts there.
    first = await _new(alice, "First second", at=SUNDAY_W45, assignees=[alice.id])
    await _move(alice, first, "DONE", W46_START)

    draft = await _draft(alice, w46, TUESDAY_W47)
    assert draft.done == f"- UL-{first} First second\n- UL-{last} Last second"

    w47 = await _cycle(TUESDAY_W47)
    assert (await _draft(alice, w47, TUESDAY_W47)).done == f"- UL-{next_week} Next week"


async def test_reopened_ticket_is_not_done_and_shows_once(alice):
    w46 = await _cycle(TUESDAY_W46)
    tid = await _new(alice, "Flaky", at=TUESDAY_W46, assignees=[alice.id], cycle="current")
    await _move(alice, tid, "DONE", TUESDAY_W46)
    await _move(alice, tid, "IN_PROGRESS", WEDNESDAY_W46)

    draft = await _draft(alice, w46, FRIDAY_W46)
    assert draft.done == ""
    assert draft.planned == f"- UL-{tid} Flaky"


async def test_in_review_counts_for_the_assignee_and_done_wins(alice, bob):
    w46 = await _cycle(TUESDAY_W46)
    review = await _new(
        alice, "Under review", at=TUESDAY_W46, assignees=[alice.id], cycle="current"
    )
    shipped = await _new(alice, "Shipped", at=TUESDAY_W46, assignees=[alice.id], cycle="current")
    # bob (a reviewer) moves alice's tickets: the IN_REVIEW move still lands in alice's report.
    await _move(bob, review, "IN_REVIEW", TUESDAY_W46)
    await _move(bob, shipped, "IN_REVIEW", TUESDAY_W46)
    await _move(alice, shipped, "DONE", WEDNESDAY_W46)

    draft = await _draft(alice, w46, FRIDAY_W46)
    assert draft.done == f"- UL-{shipped} Shipped\n- UL-{review} Under review (на ревью)"
    assert draft.planned == ""
    # bob moved `review` into IN_REVIEW but is not an assignee: it is not his work (API-WR-01).
    assert (await _draft(bob, w46, FRIDAY_W46)).done == ""


async def test_planned_order_filters_and_dedup(alice, bob):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    w46 = await _cycle(TUESDAY_W46)
    me = [alice.id]
    todo_low = await _new(
        alice, "Todo low", at=TUESDAY_W46, assignees=me, priority="LOW", cycle="current"
    )
    todo_urgent = await _new(
        alice, "Todo urgent", at=TUESDAY_W46, assignees=me, priority="URGENT", cycle="current"
    )
    backlog = await _new(
        alice, "Backlog", at=TUESDAY_W46, assignees=me, status="BACKLOG", cycle="next"
    )
    blocked = await _new(
        alice, "Blocked", at=TUESDAY_W46, assignees=me, status="BLOCKED", cycle="current"
    )
    review = await _new(
        alice, "Review", at=TUESDAY_W46, assignees=me, status="IN_REVIEW", cycle="current"
    )
    started = await _new(alice, "Started", at=TUESDAY_W46, assignees=me, cycle="current")
    await _move(alice, started, "IN_PROGRESS", TUESDAY_W46)
    # Never planned: IDEA, DONE, WONTFIX, no cycle, someone else's ticket.
    await _new(alice, "Idea", at=TUESDAY_W46, assignees=me, status="IDEA", cycle="current")
    await _new(alice, "Done", at=TUESDAY_W46, assignees=me, status="DONE", cycle="current")
    await _new(alice, "Dropped", at=TUESDAY_W46, assignees=me, status="WONTFIX", cycle="current")
    await _new(alice, "Unplanned", at=TUESDAY_W46, assignees=me)
    await _new(alice, "Bob's", at=TUESDAY_W46, assignees=[bob.id], cycle="current")

    draft = await _draft(alice, w46, FRIDAY_W46)
    assert draft.done == ""  # created as DONE: no STATUS_CHANGE, so not drafted (A4)
    assert draft.planned.split("\n") == [
        f"- UL-{started} Started",
        f"- UL-{review} Review",
        f"- UL-{blocked} Blocked",
        f"- UL-{todo_urgent} Todo urgent",
        f"- UL-{todo_low} Todo low",
        f"- UL-{backlog} Backlog",
    ]
    assert draft.blocked_hints == [(blocked, "Blocked")]


async def test_titles_are_one_line_and_cut(alice):
    w46 = await _cycle(TUESDAY_W46)
    title = "First line\n" + "x" * 300
    tid = await _new(alice, title, at=TUESDAY_W46, assignees=[alice.id], cycle="current")

    draft = await _draft(alice, w46, FRIDAY_W46)
    prefix = f"- UL-{tid} "
    assert draft.planned.startswith(prefix + "First line x")
    line_title = draft.planned[len(prefix) :]
    assert "\n" not in draft.planned
    assert len(line_title) == 120 and line_title.endswith("…")


async def test_blocked_tickets_are_hints_never_problems(alice):
    w46 = await _cycle(TUESDAY_W46)
    low = await _new(
        alice,
        "Waiting on infra",
        at=TUESDAY_W46,
        assignees=[alice.id],
        status="BLOCKED",
        priority="LOW",
    )
    high = await _new(
        alice,
        "Waiting on design",
        at=TUESDAY_W46,
        assignees=[alice.id],
        status="BLOCKED",
        priority="HIGH",
    )

    draft = await _draft(alice, w46, FRIDAY_W46)
    assert draft.blocked_hints == [(high, "Waiting on design"), (low, "Waiting on infra")]
    with _travel(FRIDAY_W46):
        async with SessionLocal() as db:
            view = await report_service.open_report(db, actor=alice)
            await db.commit()
    assert view.problems == ""
    assert view.blocked_hints == draft.blocked_hints
    assert "Waiting" not in view.done + view.planned + view.problems


async def test_draft_is_deterministic_and_empty_week_is_empty(alice, bob):
    w46 = await _cycle(TUESDAY_W46)
    a = await _new(alice, "One", at=TUESDAY_W46, assignees=[alice.id], cycle="current")
    b = await _new(alice, "Two", at=TUESDAY_W46, assignees=[alice.id], cycle="current")
    await _move(alice, b, "DONE", WEDNESDAY_W46)
    await _move(alice, a, "DONE", WEDNESDAY_W46)  # same instant: id breaks the tie

    first = await _draft(alice, w46, FRIDAY_W46)
    second = await _draft(alice, w46, FRIDAY_W46)
    assert first == second
    assert first.done == f"- UL-{a} One\n- UL-{b} Two"

    empty = await _draft(bob, w46, FRIDAY_W46)
    assert (empty.done, empty.planned, empty.blocked_hints) == ("", "", [])
    with _travel(FRIDAY_W46):
        async with SessionLocal() as db:
            view = await report_service.open_report(db, actor=bob)
            await db.commit()
    assert (view.done, view.planned, view.problems) == ("", "", "")
    assert view.problems_hint == report_service.PROBLEMS_HINT
