"""GitHub facts in the Friday draft (D-27, REP-06; T-04-51).

A DONE ticket's «Что сделано» line names the driving, non-revert PRs merged for it
(`(PR #12)`, `(PR #12, #14)`); linked-only and revert PRs are never listed, and an IN_REVIEW line
keeps ` (на ревью)` without a PR suffix. «Сложности» stays the member's own words: review and CI
trouble on the member's own open PRs comes back only as separate `github_hints`. Everything is
read from stored snapshots (no GitHub call at draft time), so two builds over the same data are
byte-identical.

Ticket moves go through `ticket_service` at pinned instants; PR links are seeded directly (the
webhook path that writes them is covered elsewhere). Week 2026-W46 runs 2026-11-08 21:00 UTC →
2026-11-15 21:00 UTC.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import time_machine

from src.core.db import SessionLocal
from src.models import Cycle, Ticket, TicketGitLink, User
from src.services import cycle_service, report_service, ticket_service

REPO = "ulbi-project-group-12/project-tracker"
TUESDAY_W46 = datetime(2026, 11, 10, 9, tzinfo=UTC)
WEDNESDAY_W46 = datetime(2026, 11, 11, 9, tzinfo=UTC)
FRIDAY_W46 = datetime(2026, 11, 13, 12, tzinfo=UTC)


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _new(reporter: User, title: str, *, assignees: list[int], at: datetime = TUESDAY_W46):
    with _travel(at):
        async with SessionLocal() as db:
            t = await ticket_service.create_ticket(
                db,
                actor=reporter,
                title=title,
                body_md="",
                area="BACKEND",
                status="TODO",
                priority="MEDIUM",
                type="TASK",
                assignees=assignees,
                labels=[],
                due_date=None,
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
    with _travel(at):
        async with SessionLocal() as db:
            cycle = await cycle_service.ensure_current(db)
            await db.commit()
            return cycle


async def _draft(user: User, cycle: Cycle, at: datetime = FRIDAY_W46):
    with _travel(at):
        async with SessionLocal() as db:
            return await report_service.build_draft(db, user=user, cycle=cycle)


async def _pr(ticket_id: int, number: int, **fields: Any) -> None:
    values: dict[str, Any] = {
        "ticket_id": ticket_id,
        "repo_full_name": REPO,
        "kind": "pr",
        "pr_number": number,
        "ref": f"feat/pr-{number}",
        "title": f"PR {number}",
        "url": f"https://github.com/{REPO}/pull/{number}",
        "state": "merged",
        "draft": False,
        "base_ref": "main",
        "default_branch": "main",
        "drives": True,
        "review_state": "approved",
        "ready_at": datetime(2026, 11, 10, 8, tzinfo=UTC),
        "gh_updated_at": datetime(2026, 11, 11, 8, tzinfo=UTC),
        **fields,
    }
    async with SessionLocal() as db:
        db.add(TicketGitLink(**values))
        await db.commit()


async def _done(alice: User, title: str) -> int:
    tid = await _new(alice, title, assignees=[alice.id])
    await _move(alice, tid, "DONE", WEDNESDAY_W46)
    return tid


# ── Task 1: the merged PR on a finished ticket's line ────────────────────────


async def test_a_done_line_names_its_merged_pr(alice):
    w46 = await _cycle(TUESDAY_W46)
    tid = await _done(alice, "Login form")
    await _pr(tid, 12)

    assert (await _draft(alice, w46)).done == f"- UL-{tid} Login form (PR #12)"


async def test_several_merged_prs_are_listed_in_number_order(alice):
    w46 = await _cycle(TUESDAY_W46)
    tid = await _done(alice, "Login form")
    await _pr(tid, 14)
    await _pr(tid, 12)

    assert (await _draft(alice, w46)).done == f"- UL-{tid} Login form (PR #12, #14)"


async def test_linked_only_revert_open_and_closed_prs_are_never_listed(alice):
    w46 = await _cycle(TUESDAY_W46)
    tid = await _done(alice, "Login form")
    await _pr(tid, 12)
    await _pr(tid, 20, drives=False)
    await _pr(tid, 21, is_revert=True)
    await _pr(tid, 22, state="open")
    await _pr(tid, 23, state="closed")

    assert (await _draft(alice, w46)).done == f"- UL-{tid} Login form (PR #12)"


async def test_a_long_title_is_cut_before_the_suffix(alice):
    w46 = await _cycle(TUESDAY_W46)
    tid = await _done(alice, "x" * 300)
    await _pr(tid, 12)

    line = (await _draft(alice, w46)).done
    assert line == f"- UL-{tid} {'x' * 119}… (PR #12)"


async def test_an_in_review_line_keeps_its_suffix_and_no_pr(alice):
    w46 = await _cycle(TUESDAY_W46)
    tid = await _new(alice, "Under review", assignees=[alice.id])
    await _move(alice, tid, "IN_REVIEW", WEDNESDAY_W46)
    await _pr(tid, 12)

    assert (await _draft(alice, w46)).done == f"- UL-{tid} Under review (на ревью)"


async def test_without_github_rows_the_draft_is_the_phase_3_draft(alice):
    w46 = await _cycle(TUESDAY_W46)
    tid = await _done(alice, "Login form")

    first = await _draft(alice, w46)
    assert first.done == f"- UL-{tid} Login form"
    await _pr(tid, 12)
    again = await _draft(alice, w46)
    assert again == await _draft(alice, w46)
