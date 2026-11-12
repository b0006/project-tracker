"""Team status over REST and MCP (DASH-01, DASH-05, DASH-06; D-13, D-14, D-19).

Time is pinned with time-machine in every test (ADR 0013). Friday 2026-11-13 12:00 UTC is in week
2026-W46; Moscow is UTC+3, so 20:59 UTC is 23:59 Moscow and 21:00 UTC is the next Moscow day.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
import time_machine
from sqlalchemy import event, select

from src import mcp_server as m
from src.core.db import SessionLocal, engine
from src.models import Cycle, Ticket
from src.services import (
    cycle_service,
    daily_service,
    team_query_service,
    ticket_service,
    user_service,
)

from .conftest import _make_sub_lead

FRIDAY = datetime(2026, 11, 13, 12, tzinfo=UTC)
PERSON_NUMBER_SUFFIXES = ("_count", "count", "score", "rank", "percent")


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _ticket(
    actor,
    title: str,
    *,
    status: str = "TODO",
    priority: str = "MEDIUM",
    assignees: tuple = (),
    labels: list | None = None,
    in_cycle: bool = False,
) -> int:
    """A ticket created through `ticket_service` (so events and watchers are real), optionally
    planned into the active cycle. Call it inside a time-machine block."""
    async with SessionLocal() as db:
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title=title,
            body_md="",
            area="BACKEND",
            status=status,
            priority=priority,
            type="TASK",
            assignees=[u.id for u in assignees],
            labels=labels or [],
            due_date=None,
        )
        if in_cycle:
            active = await cycle_service.ensure_current(db)
            await cycle_service.add_ticket(db, actor=actor, cycle=active, ticket=t, reason="plan")
        await db.commit()
        return t.id


async def _set_ticket(ticket_id: int, **fields) -> None:
    """Raw column writes for fixtures only (legacy label values, a fixed `created_at`)."""
    async with SessionLocal() as db:
        t = await db.get(Ticket, ticket_id)
        assert t is not None
        for name, value in fields.items():
            setattr(t, name, value)
        await db.commit()


async def _status() -> team_query_service.TeamStatus:
    async with SessionLocal() as db:
        result = await team_query_service.team_status(db)
        await db.commit()
        return result


def _person(status, user):
    return next(p for p in status.people if p.user.id == user.id)


async def _rest(client, login, user, path: str) -> dict:
    auth = await login(client, user.username)
    r = await client.get(f"/api/v1{path}", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


# ── Ordering ─────────────────────────────────────────────────────────────────


async def test_people_are_in_name_order_never_by_load(mk_user, lead):
    boris2 = await mk_user("boris2", "Boris")
    anna = await mk_user("anna", "anna")
    boris = await mk_user("Boris", "Boris")
    with _travel(FRIDAY):
        # Boris2 is the busiest: still listed after Boris (name tie → username).
        for i in range(3):
            await _ticket(boris2, f"busy {i}", status="IN_PROGRESS", assignees=(boris2,))
        status = await _status()
    assert [p.user.username for p in status.people] == ["anna", "Boris", "boris2", "lead"]
    assert [p.user.id for p in status.people] == [anna.id, boris.id, boris2.id, lead.id]


async def test_groups_and_in_card_order(alice):
    with _travel(FRIDAY):
        low = await _ticket(alice, "low", status="IN_PROGRESS", priority="LOW", assignees=(alice,))
        urgent = await _ticket(
            alice, "urgent", status="IN_PROGRESS", priority="URGENT", assignees=(alice,)
        )
        high_a = await _ticket(
            alice, "high a", status="IN_PROGRESS", priority="HIGH", assignees=(alice,)
        )
        high_b = await _ticket(
            alice, "high b", status="IN_PROGRESS", priority="HIGH", assignees=(alice,)
        )
        review = await _ticket(alice, "review", status="IN_REVIEW", assignees=(alice,))
        blocked = await _ticket(alice, "blocked", status="BLOCKED", assignees=(alice,))
        await _ticket(alice, "todo", status="TODO", assignees=(alice,))
        await _ticket(alice, "done", status="DONE", assignees=(alice,))
        p = _person(await _status(), alice)
    assert [t.id for t in p.current] == [urgent, high_a, high_b, low]
    assert [t.id for t in p.in_review] == [review]
    assert [t.id for t in p.blocked] == [blocked]
    assert p.current[0].key == f"UL-{urgent}"
    assert p.free is False and p.suggested_next is None


async def test_blocked_only_is_free(alice):
    with _travel(FRIDAY):
        await _ticket(alice, "blocked", status="BLOCKED", assignees=(alice,))
        p = _person(await _status(), alice)
    assert p.free is True
    assert [t.title for t in p.blocked] == ["blocked"]


# ── Free + suggested next (D-14, DASH-05, edge row 19) ───────────────────────


async def test_free_people_get_distinct_suggestions_then_repeat(alice, bob, carol, mk_user):
    dave = await mk_user("dave", "Dave")
    with _travel(FRIDAY):
        await _ticket(dave, "dave works", status="IN_PROGRESS", assignees=(dave,))
        medium = await _ticket(dave, "medium", priority="MEDIUM", in_cycle=True)
        urgent = await _ticket(dave, "urgent", status="BACKLOG", priority="URGENT", in_cycle=True)
        # Never suggested: an IDEA, closed tickets, an assigned one, one outside the cycle and an
        # in-progress unassigned one.
        await _ticket(dave, "idea", status="IDEA", priority="URGENT", in_cycle=True)
        await _ticket(dave, "done", status="DONE", priority="URGENT", in_cycle=True)
        await _ticket(dave, "wontfix", status="WONTFIX", priority="URGENT", in_cycle=True)
        await _ticket(dave, "mine", priority="URGENT", assignees=(dave,), in_cycle=True)
        await _ticket(dave, "not this week", priority="URGENT")
        await _ticket(dave, "unowned wip", status="IN_PROGRESS", priority="URGENT", in_cycle=True)
        status = await _status()
    by_name = {p.user.username: p for p in status.people}
    assert by_name["dave"].free is False and by_name["dave"].suggested_next is None
    # Roster order: Alice, Bob, Carol (free) → urgent, medium, then urgent again.
    assert by_name["alice"].suggested_next.id == urgent
    assert by_name["bob"].suggested_next.id == medium
    assert by_name["carol"].suggested_next.id == urgent
    assert by_name["alice"].suggested_next.key == f"UL-{urgent}"


async def test_no_candidates_gives_no_suggestion(alice):
    with _travel(FRIDAY):
        await _ticket(alice, "assigned", assignees=(alice,), in_cycle=True)
        p = _person(await _status(), alice)
    assert p.free is True and p.suggested_next is None


# ── Last active by TEAM_TZ day ───────────────────────────────────────────────


async def test_last_active_is_the_team_day_of_the_latest_own_event(alice, bob, carol):
    with _travel(datetime(2026, 11, 10, 9, tzinfo=UTC)):
        await _ticket(alice, "earlier")
        await _ticket(bob, "earlier")
    with _travel(datetime(2026, 11, 12, 20, 59, tzinfo=UTC)):  # Thu 23:59 Moscow
        await _ticket(alice, "late thursday")
    with _travel(datetime(2026, 11, 12, 21, 0, tzinfo=UTC)):  # Fri 00:00 Moscow
        await _ticket(bob, "friday midnight")
    with _travel(FRIDAY):
        status = await _status()
    assert status.today.isoformat() == "2026-11-13"
    assert _person(status, alice).last_active_on.isoformat() == "2026-11-12"
    assert _person(status, bob).last_active_on.isoformat() == "2026-11-13"
    carol_row = _person(status, carol)
    assert carol_row.last_active_on is None
    assert carol_row.free is True


async def test_today_is_the_team_date_not_the_utc_date(alice):
    with _travel(datetime(2026, 11, 12, 22, 30, tzinfo=UTC)):  # Fri 01:30 Moscow
        status = await _status()
    assert status.today.isoformat() == "2026-11-13"


async def test_a_comment_counts_as_activity(client, alice, bob, login):
    with _travel(datetime(2026, 11, 10, 9, tzinfo=UTC)):
        tid = await _ticket(alice, "a ticket")
    with _travel(datetime(2026, 11, 12, 9, tzinfo=UTC)):
        auth = await login(client, bob.username)
        r = await client.post(
            f"/api/v1/tickets/UL-{tid}/comments", json={"body_md": "hi"}, headers=auth
        )
        assert r.status_code == 201, r.text
    with _travel(FRIDAY):
        status = await _status()
    assert _person(status, bob).last_active_on.isoformat() == "2026-11-12"


# ── Small teams and a fresh database (edge row 21) ───────────────────────────


async def test_only_the_caller_and_a_fresh_db_without_a_cycle(client, alice, login):
    async with SessionLocal() as db:
        assert (await db.execute(select(Cycle))).scalars().all() == []
    with _travel(FRIDAY):
        body = await _rest(client, login, alice, "/team/status")
    assert [p["username"] for p in body["people"]] == ["alice"]
    assert body["cycle"] == {"key": "2026-W46", "first_day": "2026-11-09", "last_day": "2026-11-13"}
    async with SessionLocal() as db:
        cycles = (await db.execute(select(Cycle))).scalars().all()
    assert [(c.key, c.status) for c in cycles] == [("2026-W46", "active")]


async def test_inactive_users_are_not_listed(alice, bob):
    async with SessionLocal() as db:
        u = await db.get(type(bob), bob.id)
        u.is_active = False
        await db.commit()
    with _travel(FRIDAY):
        status = await _status()
    assert [p.user.username for p in status.people] == ["alice"]


# ── No per-person numbers (prohibition DASH-01) ──────────────────────────────


async def test_people_carry_no_counts_scores_ranks_or_percentages(client, alice, bob, login):
    with _travel(FRIDAY):
        await _ticket(alice, "wip", status="IN_PROGRESS", assignees=(alice,))
        await _ticket(alice, "free one", in_cycle=True)
        body = await _rest(client, login, alice, "/team/status")
    for person in body["people"]:
        bad = [k for k in person if k.lower().endswith(PERSON_NUMBER_SUFFIXES)]
        assert not bad, bad
        assert not any(k in person for k in ("idle", "inactive", "stuck", "load", "workload"))
    assert set(body["people"][0]) == {
        "id",
        "username",
        "name",
        "avatar_color",
        "current",
        "in_review",
        "blocked",
        "last_active_on",
        "free",
        "suggested_next",
        "open_prs",
        "wip",  # the one per-person number, nested and only the WIP count (D-05)
        "daily",  # today's daily: a flag and a time, no count (D-12)
    }
    assert body["people"][0]["open_prs"] == []
    assert set(body["people"][0]["wip"]) == {"count", "limit", "over"}
    assert set(body["people"][0]["daily"]) == {"posted", "posted_at", "on_time"}


# ── WIP state (FLOW-02; D-05) ────────────────────────────────────────────────

DEFAULT_LIMITS = {"person": 1, "blocked_extra": 1, "person_with_blocked": 2, "review": 5}


async def _wip_fixture(alice, bob) -> None:
    """alice holds 2 IN_PROGRESS tickets; 5 tickets wait for review team-wide (bob's and none)."""
    await _ticket(alice, "wip 1", status="IN_PROGRESS", assignees=(alice,))
    await _ticket(alice, "wip 2", status="IN_PROGRESS", assignees=(alice,))
    await _ticket(bob, "review bob", status="IN_REVIEW", assignees=(bob,))
    for i in range(4):
        await _ticket(bob, f"review {i}", status="IN_REVIEW")


async def test_team_status_carries_the_review_queue_and_each_persons_wip(
    client, alice, bob, login, as_user
):
    with _travel(FRIDAY):
        await _wip_fixture(alice, bob)
        body = await _rest(client, login, alice, "/team/status")
        as_user(bob)
        mcp = await m.team_status()
    assert body["wip"] == {
        "limits": DEFAULT_LIMITS,
        "review": {"count": 5, "limit": 5, "full": True, "over": False},
    }
    rows = {p["username"]: p for p in body["people"]}
    assert rows["alice"]["wip"] == {"count": 2, "limit": 1, "over": True}
    assert rows["bob"]["wip"] == {"count": 0, "limit": 1, "over": False}
    assert mcp["wip"] == body["wip"]
    assert [p["wip"] for p in mcp["people"]] == [p["wip"] for p in body["people"]]


async def test_the_leads_stored_limits_show_on_team_status_and_my_work(
    client, lead, alice, bob, login
):
    with _travel(FRIDAY):
        await _wip_fixture(alice, bob)
        r = await client.patch(
            "/api/v1/team/settings",
            json={
                "revision": 1,
                "wip": {"review_limit": 7},
                "overrides": [{"user_id": alice.id, "person_limit": 2}],
            },
            headers=await login(client, lead.username),
        )
        assert r.status_code == 200, r.text
        team = await _rest(client, login, alice, "/team/status")
        work = await _rest(client, login, alice, "/me/work")
    review = {"count": 5, "limit": 7, "full": False, "over": False}
    assert team["wip"] == {"limits": {**DEFAULT_LIMITS, "review": 7}, "review": review}
    rows = {p["username"]: p for p in team["people"]}
    assert rows["alice"]["wip"] == {"count": 2, "limit": 2, "over": False}
    assert rows["bob"]["wip"] == {"count": 0, "limit": 1, "over": False}
    assert work["wip"] == {
        "limits": {**DEFAULT_LIMITS, "review": 7},
        "me": {"count": 2, "limit": 2, "over": False},
        "review": review,
    }


# ── Today's daily (FLOW-04; D-12) ─────────────────────────────────────────────


async def _post_daily(user, at: datetime) -> None:
    async with SessionLocal() as db:
        await daily_service.save_my_post(
            db, actor=user, progress="did UL work", blocker=None, help_=None, revision=None, now=at
        )
        await db.commit()


async def test_team_status_says_who_posted_todays_daily(
    client, lead, alice, bob, mk_user, login, as_user
):
    gone = await mk_user("gone", "Gone")
    await _post_daily(bob, datetime(2026, 11, 12, 7, tzinfo=UTC))  # yesterday: not today's
    await _post_daily(alice, datetime(2026, 11, 13, 7, 42, tzinfo=UTC))  # 10:42 Moscow
    await _post_daily(gone, datetime(2026, 11, 13, 8, tzinfo=UTC))
    async with SessionLocal() as db:
        u = await db.get(type(gone), gone.id)
        u.is_active = False  # deactivated after posting: not on the roster, not counted
        await user_service.github_system_user(db)  # the system user: never counted
        await db.commit()
    with _travel(FRIDAY):
        body = await _rest(client, login, lead, "/team/status")
        as_user(bob)
        mcp = await m.team_status()
    assert body["daily"] == {
        "day": "2026-11-13",
        "tz": "Europe/Moscow",
        "due_at": "2026-11-13T10:00:00Z",
        "posted": 1,
        "expected": 3,
    }
    rows = {p["username"]: p["daily"] for p in body["people"]}
    assert set(rows) == {"alice", "bob", "lead"}
    assert rows["alice"] == {"posted": True, "posted_at": "2026-11-13T07:42:00Z", "on_time": True}
    assert rows["bob"] == {"posted": False, "posted_at": None, "on_time": None}
    assert rows["lead"] == {"posted": False, "posted_at": None, "on_time": None}
    assert mcp["daily"] == body["daily"]
    assert [p["daily"] for p in mcp["people"]] == [p["daily"] for p in body["people"]]


async def test_a_post_after_the_due_time_is_posted_not_on_time(alice):
    await _post_daily(alice, datetime(2026, 11, 13, 11, tzinfo=UTC))  # 14:00 Moscow
    with _travel(FRIDAY):
        status = await _status()
    assert status.daily.posted == 1 and status.daily.expected == 1
    assert status.daily.day == date(2026, 11, 13)
    d = _person(status, alice).daily
    assert d.posted is True and d.on_time is False
    assert d.posted_at == datetime(2026, 11, 13, 11, tzinfo=UTC)


async def test_the_daily_day_turns_at_midnight_team_time(alice):
    await _post_daily(alice, datetime(2026, 11, 13, 7, tzinfo=UTC))
    with _travel(datetime(2026, 11, 13, 21, tzinfo=UTC)):  # 00:00 Moscow, Saturday
        status = await _status()
    assert status.daily.day == date(2026, 11, 14)
    assert status.daily.posted == 0
    assert _person(status, alice).daily.posted is False


# ── REST and MCP parity (DASH-06, edge row 20) ───────────────────────────────


async def test_rest_and_mcp_return_the_same_team_status(client, alice, bob, login, as_user):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(bob)
    with _travel(FRIDAY):
        await _ticket(alice, "wip", status="IN_PROGRESS", assignees=(alice,))
        await _ticket(bob, "review", status="IN_REVIEW", assignees=(bob, alice))
        await _ticket(bob, "take me", priority="HIGH", in_cycle=True)
        rest = await _rest(client, login, alice, "/team/status")
        as_user(bob)
        mcp = await m.team_status()
    assert mcp == rest
    assert [p["username"] for p in mcp["people"]] == ["alice", "bob"]
    assert mcp["people"][0]["current"][0]["title"] == "wip"  # plain short title, like list rows
    assert mcp["today"] == "2026-11-13"


# ── Query count backstop (T-03-24) ───────────────────────────────────────────


async def test_nine_people_cost_a_handful_of_queries(mk_user):
    users = [await mk_user(f"user{i}", f"User {i}") for i in range(9)]
    with _travel(FRIDAY):
        for i, u in enumerate(users):
            await _ticket(u, f"wip {i}", status="IN_PROGRESS", assignees=(u,))
            await _ticket(u, f"blocked {i}", status="BLOCKED", assignees=(u,))
            await _ticket(u, f"free {i}", in_cycle=True)
        statements: list[str] = []

        def _count(conn, cursor, statement, *args):
            statements.append(statement)

        event.listen(engine.sync_engine, "before_cursor_execute", _count)
        try:
            status = await _status()
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", _count)
    assert len(status.people) == 9
    selects = [s for s in statements if s.lstrip().upper().startswith("SELECT")]
    # 12 before Phase 5.4, plus the WIP snapshot's 4 (limits, overrides, counts, review queue;
    # it reuses the roster), today's daily posts (1, D-12) and the recent daily blockers (1,
    # D-14; the named tickets outside the working set cost 2 more only when there are some):
    # constant in the number of people, never one per person.
    assert len(selects) <= 18, selects
