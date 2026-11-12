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

import pytest
import time_machine

from src import mcp_server as m
from src.core.config import settings
from src.core.db import SessionLocal
from src.mcp_server.serializers import untrusted
from src.models import Cycle, Ticket, TicketGitLink, User
from src.services import cycle_service, report_service, ticket_service

from .conftest import _make_sub_lead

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


# ── Task 2: review and CI trouble on the member's own PRs, as hints ──────────


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


@pytest.fixture(autouse=True)
def _stuck_after_three(monkeypatch):
    monkeypatch.setattr(settings, "STUCK_AFTER_DAYS", 3)


async def _handle(user: User, login: str) -> None:
    async with SessionLocal() as db:
        row = await db.get(User, user.id)
        assert row is not None
        row.github_login = login
        await db.commit()


def _open(**fields: Any) -> dict[str, Any]:
    """An open ready PR by `alice-gh` with no verdict yet."""
    return {
        "state": "open",
        "review_state": "review_required",
        "author_login": "alice-gh",
        "ci_state": "success",
        **fields,
    }


def _hints(draft) -> list[tuple[str, str | None]]:
    return [(h.text, h.url) for h in draft.github_hints]


def _url(n: int) -> str:
    return f"https://github.com/{REPO}/pull/{n}"


# Friday 2026-11-13 15:00 Moscow; ready Tuesday 2026-11-10 11:00 Moscow is 3 team days ago.
READY_3_DAYS = datetime(2026, 11, 10, 8, tzinfo=UTC)
READY_2_DAYS = datetime(2026, 11, 11, 8, tzinfo=UTC)


async def test_a_pr_waiting_three_days_for_review_is_a_hint_not_text(alice):
    await _handle(alice, "alice-gh")
    w46 = await _cycle(TUESDAY_W46)
    tid = await _new(alice, "Login form", assignees=[alice.id])
    await _pr(tid, 12, **_open(ready_at=READY_3_DAYS))

    draft = await _draft(alice, w46)
    assert _hints(draft) == [("PR #12 ждёт ревью 3 дня", _url(12))]
    assert "PR #12" not in draft.done + draft.planned


async def test_two_days_of_waiting_is_not_yet_a_hint(alice):
    await _handle(alice, "alice-gh")
    w46 = await _cycle(TUESDAY_W46)
    tid = await _new(alice, "Login form", assignees=[alice.id])
    await _pr(tid, 12, **_open(ready_at=READY_2_DAYS))

    assert _hints(await _draft(alice, w46)) == []


async def test_failing_ci_is_a_hint(alice):
    await _handle(alice, "alice-gh")
    w46 = await _cycle(TUESDAY_W46)
    tid = await _new(alice, "Login form", assignees=[alice.id])
    await _pr(tid, 14, **_open(ready_at=READY_2_DAYS, ci_state="failure"))

    assert _hints(await _draft(alice, w46)) == [("PR #14: CI падает", _url(14))]


async def test_review_hints_come_oldest_first_then_ci_hints_by_number(alice):
    await _handle(alice, "alice-gh")
    w46 = await _cycle(TUESDAY_W46)
    tid = await _new(alice, "Login form", assignees=[alice.id])
    await _pr(tid, 20, **_open(ready_at=READY_3_DAYS, ci_state="failure"))
    await _pr(tid, 12, **_open(ready_at=datetime(2026, 11, 5, 8, tzinfo=UTC)))
    await _pr(tid, 14, **_open(ready_at=READY_2_DAYS, ci_state="failure"))
    # A PR with a verdict no longer waits for review.
    await _pr(tid, 16, **_open(ready_at=READY_3_DAYS, review_state="approved"))

    draft = await _draft(alice, w46)
    assert _hints(draft) == [
        ("PR #12 ждёт ревью 8 дней", _url(12)),
        ("PR #20 ждёт ревью 3 дня", _url(20)),
        ("PR #14: CI падает", _url(14)),
        ("PR #20: CI падает", _url(20)),
    ]
    assert draft == await _draft(alice, w46)


async def test_only_the_members_own_prs_are_hints(alice, bob):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    await _handle(alice, "alice-gh")
    await _handle(bob, "bob-gh")
    w46 = await _cycle(TUESDAY_W46)
    tid = await _new(alice, "Login form", assignees=[alice.id, bob.id])
    await _pr(tid, 30, **_open(ready_at=READY_3_DAYS, ci_state="failure", author_login="bob-gh"))

    assert _hints(await _draft(alice, w46)) == []
    assert [t for t, _ in _hints(await _draft(bob, w46))] == [
        "PR #30 ждёт ревью 3 дня",
        "PR #30: CI падает",
    ]


async def test_rest_returns_github_hints_and_problems_stays_empty(client, login, alice):
    await _handle(alice, "alice-gh")
    await _cycle(TUESDAY_W46)
    tid = await _new(alice, "Login form", assignees=[alice.id])
    await _pr(tid, 12, **_open(ready_at=READY_3_DAYS, ci_state="failure"))

    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        r = await client.get("/api/v1/reports/me", headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["problems"] == ""
    assert body["github_hints"] == [
        {"text": "PR #12 ждёт ревью 3 дня", "url": _url(12)},
        {"text": "PR #12: CI падает", "url": _url(12)},
    ]


async def test_mcp_wraps_the_hint_text_and_agrees_with_rest(client, login, alice, as_user):
    await _handle(alice, "alice-gh")
    await _cycle(TUESDAY_W46)
    tid = await _new(alice, "Login form", assignees=[alice.id])
    await _pr(tid, 12, **_open(ready_at=READY_3_DAYS))

    as_user(alice)
    with _travel(FRIDAY_W46):
        draft = await m.draft_weekly_report()
        auth = await login(client, alice.username)
        rest = (await client.get("/api/v1/reports/me", headers=auth)).json()
    assert draft["github_hints"] == [
        {"text": untrusted(h["text"]), "url": h["url"]} for h in rest["github_hints"]
    ]
    assert draft["github_hints"] == [
        {"text": untrusted("PR #12 ждёт ревью 3 дня"), "url": _url(12)}
    ]
