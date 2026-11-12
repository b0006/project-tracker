"""Stuck tickets and cycle progress in the team status (DASH-03, DASH-04; D-15, D-16).

Time is pinned (ADR 0013). Week 2026-W46 runs Monday 2026-11-09 to Friday 2026-11-13; "today" is
Friday 2026-11-13 Moscow time. Stuck = IN_PROGRESS / IN_REVIEW / BLOCKED and the latest status
change (or the creation, when there is none) STUCK_AFTER_DAYS or more Moscow calendar days ago.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from src import mcp_server as m
from src.core.config import Settings, settings
from src.core.db import SessionLocal
from src.models import ActivityEvent, Notification, Ticket
from src.schemas.team import stuck_ticket
from src.services import daily_service, team_query_service, ticket_service

from .conftest import _make_sub_lead
from .test_team_status import FRIDAY, _rest, _status, _ticket, _travel


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


SUNDAY = datetime(2026, 11, 8, 9, tzinfo=UTC)
MONDAY = datetime(2026, 11, 9, 9, tzinfo=UTC)
TUESDAY = datetime(2026, 11, 10, 9, tzinfo=UTC)
TUESDAY_2330_MSK = datetime(2026, 11, 10, 20, 30, tzinfo=UTC)
WEDNESDAY = datetime(2026, 11, 11, 9, tzinfo=UTC)
THURSDAY = datetime(2026, 11, 12, 9, tzinfo=UTC)


async def _move(actor, ticket_id: int, status: str, at: datetime) -> None:
    with _travel(at):
        async with SessionLocal() as db:
            t = await db.get(Ticket, ticket_id)
            assert t is not None
            await ticket_service.update_ticket(db, actor=actor, ticket=t, patch={"status": status})
            await db.commit()


async def _created(actor, title: str, at: datetime, **kw) -> int:
    with _travel(at):
        return await _ticket(actor, title, **kw)


async def test_stuck_after_three_team_days_with_an_inclusive_boundary(alice, bob):
    tuesday = await _created(alice, "moved tuesday", MONDAY, assignees=(alice,))
    await _move(alice, tuesday, "IN_PROGRESS", TUESDAY)
    wednesday = await _created(alice, "moved wednesday", MONDAY, assignees=(alice,))
    await _move(alice, wednesday, "IN_PROGRESS", WEDNESDAY)
    late = await _created(bob, "moved tuesday late", MONDAY, assignees=(bob,))
    await _move(bob, late, "IN_REVIEW", TUESDAY_2330_MSK)  # 23:30 Moscow is still Tuesday
    blocked = await _created(bob, "blocked since monday", MONDAY, status="BLOCKED")
    await _created(alice, "todo", MONDAY, assignees=(alice,))
    done = await _created(alice, "done", MONDAY, assignees=(alice,))
    await _move(alice, done, "DONE", MONDAY)

    with _travel(FRIDAY):
        status = await _status()

    assert status.stuck_after_days == 3
    rows = {r.id: r for r in status.stuck}
    assert set(rows) == {tuesday, late, blocked}
    assert rows[tuesday].stuck_days == 3  # exactly the threshold counts (>=)
    assert rows[late].stuck_days == 3
    assert rows[blocked].stuck_days == 4  # no status change: its creation day counts
    assert rows[blocked].last_status_change_on.isoformat() == "2026-11-09"
    assert rows[late].last_status_change_on.isoformat() == "2026-11-10"
    # Oldest change first, then id.
    assert [r.id for r in status.stuck] == [blocked, tuesday, late]
    assert [(a.username, a.name) for a in rows[tuesday].assignees] == [("alice", "Alice")]
    assert rows[blocked].assignees == []

    # Person cards carry the same flag on the ticket (never on the person).
    alice_card = next(p for p in status.people if p.user.id == alice.id)
    by_id = {t.id: t for t in alice_card.current}
    assert by_id[tuesday].stuck_days == 3
    assert by_id[wednesday].stuck_days is None


async def test_threshold_comes_from_the_setting(alice, monkeypatch):
    monkeypatch.setenv("STUCK_AFTER_DAYS", "5")
    assert Settings().STUCK_AFTER_DAYS == 5
    monkeypatch.setattr(settings, "STUCK_AFTER_DAYS", 5)
    t = await _created(alice, "wip", MONDAY, status="IN_PROGRESS", assignees=(alice,))
    with _travel(FRIDAY):
        status = await _status()
    assert status.stuck_after_days == 5
    assert status.stuck == []  # 4 days < 5
    with _travel(datetime(2026, 11, 14, 9, tzinfo=UTC)):  # Saturday: 5 days
        status = await _status()
    assert [(r.id, r.stuck_days) for r in status.stuck] == [(t, 5)]


@pytest.mark.parametrize("value", ["0", "61", "soon"])
def test_setting_is_bounded(monkeypatch, value):
    monkeypatch.setenv("STUCK_AFTER_DAYS", value)
    with pytest.raises(ValueError):
        Settings()


async def test_stuck_list_is_team_wide_and_has_no_person_level_flags(client, alice, login):
    t = await _created(alice, "old wip", MONDAY, status="IN_PROGRESS", assignees=(alice,))
    with _travel(FRIDAY):
        body = await _rest(client, login, alice, "/team/status")
    assert body["stuck_after_days"] == 3
    assert body["prs_waiting_review"] == []
    assert body["stuck"] == [
        {
            "key": f"UL-{t}",
            "id": t,
            "title": "old wip",
            "status": "IN_PROGRESS",
            "assignees": [{"username": "alice", "name": "Alice"}],
            "stuck_days": 4,
            "last_status_change_on": "2026-11-09",
            "reasons": ["age"],
            "daily_blocker": None,
        }
    ]
    person = body["people"][0]
    assert person["current"][0]["stuck_days"] == 4
    assert not any(k in person for k in ("stuck", "stuck_days", "idle", "inactive"))


# ── Daily blockers feed the stuck list (FLOW-05; D-14) ───────────────────────


async def _daily(
    user, at: datetime, *, progress: str | None = None, blocker: str | None = None, help_=None
) -> None:
    """`user` saves a new daily for `at`'s team day (their first save that day)."""
    async with SessionLocal() as db:
        await daily_service.save_my_post(
            db, actor=user, progress=progress, blocker=blocker, help_=help_, revision=None, now=at
        )
        await db.commit()


async def _blocker(user, at: datetime, text: str) -> None:
    await _daily(user, at, blocker=text)


async def test_tracer_a_blocker_in_todays_daily_flags_the_ticket(alice):
    t = await _created(alice, "fresh wip", MONDAY, assignees=(alice,))
    await _move(alice, t, "IN_PROGRESS", FRIDAY - timedelta(hours=1))
    await _blocker(alice, FRIDAY, f"UL-{t} waits on the API keys")

    with _travel(FRIDAY):
        status = await _status()

    assert [r.id for r in status.stuck] == [t]
    row = status.stuck[0]
    assert row.reasons == ["daily_blocker"]
    assert row.stuck_days == 0  # its real age: the status moved an hour ago
    assert row.daily_blocker is not None
    assert (row.daily_blocker.user_id, row.daily_blocker.user_name) == (alice.id, alice.name)
    assert row.daily_blocker.day == date(2026, 11, 13)
    rest = stuck_ticket(row).model_dump(mode="json")
    assert rest["daily_blocker"] == {"user_id": alice.id, "user_name": "Alice", "day": "2026-11-13"}


async def test_the_blocker_window_is_today_and_yesterday_by_default(alice, monkeypatch):
    mon = await _created(alice, "named monday", MONDAY - timedelta(hours=1))
    tue = await _created(alice, "named tuesday", MONDAY - timedelta(hours=1))
    wed = await _created(alice, "named wednesday", MONDAY - timedelta(hours=1))
    await _blocker(alice, MONDAY, f"UL-{mon}")
    await _blocker(alice, TUESDAY, f"UL-{tue}")
    await _blocker(alice, WEDNESDAY, f"UL-{wed}")

    with _travel(WEDNESDAY + timedelta(hours=1)):
        status = await _status()
    assert [r.id for r in status.stuck] == [tue, wed]  # Monday's is two team days ago
    assert [r.daily_blocker.day for r in status.stuck] == [date(2026, 11, 10), date(2026, 11, 11)]

    monkeypatch.setattr(settings, "DAILY_BLOCKER_WINDOW_DAYS", 1)
    with _travel(WEDNESDAY + timedelta(hours=1)):
        status = await _status()
    assert [r.id for r in status.stuck] == [wed]


def test_the_blocker_window_defaults_to_two_days(monkeypatch):
    monkeypatch.delenv("DAILY_BLOCKER_WINDOW_DAYS", raising=False)
    assert Settings().DAILY_BLOCKER_WINDOW_DAYS == 2
    monkeypatch.setenv("DAILY_BLOCKER_WINDOW_DAYS", "14")
    assert Settings().DAILY_BLOCKER_WINDOW_DAYS == 14


@pytest.mark.parametrize("value", ["0", "15", "soon"])
def test_the_blocker_window_is_bounded(monkeypatch, value):
    monkeypatch.setenv("DAILY_BLOCKER_WINDOW_DAYS", value)
    with pytest.raises(ValueError):
        Settings()


async def test_only_open_tickets_are_flagged_whatever_their_status(alice):
    ids = {
        s: await _created(alice, s.lower(), MONDAY, status=s)
        for s in ("DONE", "WONTFIX", "TODO", "BACKLOG", "IDEA")
    }
    await _blocker(alice, FRIDAY, " ".join(f"UL-{i}" for i in ids.values()))

    with _travel(FRIDAY):
        status = await _status()

    # Blocker-only rows (A7): any open status, by mention time, then id; never DONE / WONTFIX.
    assert [(r.id, r.status) for r in status.stuck] == [
        (ids["TODO"], "TODO"),
        (ids["BACKLOG"], "BACKLOG"),
        (ids["IDEA"], "IDEA"),
    ]
    assert all(r.reasons == ["daily_blocker"] for r in status.stuck)
    assert all(r.stuck_days == 4 for r in status.stuck)  # the real age, from Monday's creation


async def test_progress_and_help_mentions_do_not_flag(alice):
    a = await _created(alice, "in progress", MONDAY, status="IN_PROGRESS", assignees=(alice,))
    b = await _created(alice, "needs help", MONDAY, assignees=(alice,))
    await _move(alice, a, "IN_REVIEW", FRIDAY - timedelta(hours=2))
    await _daily(alice, FRIDAY, progress=f"UL-{a} almost there", help_=f"UL-{b} who knows SSO?")

    with _travel(FRIDAY):
        status = await _status()

    assert status.stuck == []
    card = next(p for p in status.people if p.user.id == alice.id)
    assert [(t.id, t.reasons, t.daily_blocker) for t in card.in_review] == [(a, [], None)]


async def test_the_newest_mention_names_who_flagged_it(alice, bob):
    t1 = await _created(alice, "named twice", MONDAY)
    t2 = await _created(alice, "named twice today", MONDAY)
    await _blocker(alice, TUESDAY, f"UL-{t1}")
    await _blocker(bob, WEDNESDAY - timedelta(hours=2), f"UL-{t1} UL-{t2}")
    await _blocker(alice, WEDNESDAY, f"UL-{t2}")  # the same day, saved later

    with _travel(WEDNESDAY + timedelta(hours=1)):
        status = await _status()

    rows = {r.id: r for r in status.stuck}
    assert rows[t1].daily_blocker is not None and rows[t2].daily_blocker is not None
    assert (rows[t1].daily_blocker.user_name, rows[t1].daily_blocker.day) == (
        "Bob",
        date(2026, 11, 11),
    )
    assert rows[t2].daily_blocker.user_id == alice.id  # the later save wins the tie on the day


async def test_an_age_stuck_ticket_named_in_a_daily_keeps_its_row_and_gains_the_reason(alice):
    t = await _created(alice, "old wip", SUNDAY, status="IN_PROGRESS", assignees=(alice,))
    await _blocker(alice, FRIDAY, f"UL-{t} still waiting")

    with _travel(FRIDAY):
        status = await _status()

    assert len(status.stuck) == 1  # one row, never twice
    row = status.stuck[0]
    assert (row.id, row.stuck_days, row.reasons) == (t, 5, ["age", "daily_blocker"])
    assert row.last_status_change_on == date(2026, 11, 8)
    assert row.daily_blocker is not None and row.daily_blocker.user_name == "Alice"
    card = next(p for p in status.people if p.user.id == alice.id)
    assert [(c.id, c.stuck_days, c.reasons) for c in card.current] == [
        (t, 5, ["age", "daily_blocker"])
    ]


async def test_age_rows_come_first_then_blocker_rows_by_mention_time(alice, bob):
    newer_age = await _created(alice, "age 4", MONDAY, status="IN_PROGRESS", assignees=(alice,))
    older_age = await _created(bob, "age 5", SUNDAY, status="BLOCKED", assignees=(bob,))
    named_late = await _created(alice, "named late", MONDAY)
    named_early = await _created(alice, "named early", MONDAY)
    await _blocker(bob, FRIDAY - timedelta(hours=3), f"UL-{named_early}")
    await _blocker(alice, FRIDAY - timedelta(hours=1), f"UL-{named_late} UL-{newer_age}")

    with _travel(FRIDAY):
        status = await _status()

    assert [(r.id, r.reasons) for r in status.stuck] == [
        (older_age, ["age"]),  # the age part exactly as before: oldest change first
        (newer_age, ["age", "daily_blocker"]),
        (named_early, ["daily_blocker"]),  # then by mention time, oldest first (not by id)
        (named_late, ["daily_blocker"]),
    ]
    assert [r.stuck_days for r in status.stuck] == [5, 4, 4, 4]


async def _db_state() -> tuple[int, int, list[tuple[int, str, datetime]]]:
    async with SessionLocal() as db:
        events = (await db.execute(select(func.count()).select_from(ActivityEvent))).scalar_one()
        notes = (await db.execute(select(func.count()).select_from(Notification))).scalar_one()
        tickets = (
            await db.execute(
                select(Ticket.id, Ticket.status, Ticket.updated_at).order_by(Ticket.id)
            )
        ).all()
    return events, notes, [tuple(t) for t in tickets]


async def test_naming_a_blocker_writes_nothing_to_tickets(alice, bob):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    wip = await _created(alice, "wip", WEDNESDAY, status="IN_PROGRESS", assignees=(bob,))
    todo = await _created(alice, "todo", WEDNESDAY, assignees=(bob,))
    with _travel(FRIDAY):
        await _status()  # the week's cycle exists before the baseline
    before = await _db_state()

    await _blocker(alice, FRIDAY, f"UL-{wip} and UL-{todo} wait on @bob")
    with _travel(FRIDAY):
        status = await _status()
        async with SessionLocal() as db:
            await team_query_service.my_work(db, actor=bob)
            await db.commit()

    assert {r.id for r in status.stuck} == {wip, todo}
    assert await _db_state() == before  # no event, no notification, no status (never BLOCKED)


async def test_a_person_card_row_named_today_keeps_stuck_days_null(alice):
    t = await _created(alice, "moved yesterday", MONDAY, assignees=(alice,))
    await _move(alice, t, "IN_PROGRESS", THURSDAY)
    await _blocker(alice, FRIDAY, f"UL-{t}")

    with _travel(FRIDAY):
        status = await _status()

    card = next(p for p in status.people if p.user.id == alice.id)
    row = card.current[0]
    assert (row.id, row.stuck_days, row.reasons) == (t, None, ["daily_blocker"])
    assert row.daily_blocker is not None and row.daily_blocker.day == date(2026, 11, 13)
    assert [(r.id, r.stuck_days) for r in status.stuck] == [(t, 1)]  # the real age


async def test_mcp_team_status_carries_the_daily_blocker_like_rest(
    client, alice, bob, login, as_user
):
    t = await _created(alice, "fresh wip", THURSDAY, status="IN_PROGRESS", assignees=(alice,))
    await _blocker(bob, FRIDAY - timedelta(hours=1), f"UL-{t} needs the staging DB")
    with _travel(FRIDAY):
        rest = await _rest(client, login, alice, "/team/status")
        as_user(alice)
        mcp = await m.team_status()
    assert mcp == rest
    flag = {"user_id": bob.id, "user_name": "Bob", "day": "2026-11-13"}
    assert [(r["id"], r["reasons"], r["daily_blocker"]) for r in mcp["stuck"]] == [
        (t, ["daily_blocker"], flag)
    ]
    assert mcp["stuck"][0]["stuck_days"] == 1
    current = mcp["people"][0]["current"][0]
    assert (current["stuck_days"], current["reasons"], current["daily_blocker"]) == (
        None,
        ["daily_blocker"],
        flag,
    )


# ── Cycle progress (D-16, edge row 17) ───────────────────────────────────────


async def test_cycle_progress_counts_done_over_everything_but_wontfix(alice):
    with _travel(FRIDAY):
        for title, status in (("a", "DONE"), ("b", "DONE"), ("c", "WONTFIX"), ("d", "TODO")):
            await _ticket(alice, title, status=status, in_cycle=True)
        await _ticket(alice, "outside", status="DONE")
        status = await _status()
    p = status.cycle_progress
    assert (p.key, p.first_day.isoformat(), p.last_day.isoformat()) == (
        "2026-W46",
        "2026-11-09",
        "2026-11-13",
    )
    assert (p.done, p.total) == (2, 3)


async def test_an_empty_cycle_is_zero_of_zero(client, alice, login):
    with _travel(FRIDAY):
        body = await _rest(client, login, alice, "/team/status")
    assert body["cycle_progress"] == {
        "key": "2026-W46",
        "first_day": "2026-11-09",
        "last_day": "2026-11-13",
        "done": 0,
        "total": 0,
    }


# ── REST and MCP parity ──────────────────────────────────────────────────────


async def test_mcp_team_status_carries_stuck_and_progress_like_rest(client, alice, login, as_user):
    await _created(alice, "old wip", MONDAY, status="IN_PROGRESS", assignees=(alice,))
    with _travel(FRIDAY):
        await _ticket(alice, "done", status="DONE", in_cycle=True)
        rest = await _rest(client, login, alice, "/team/status")
        as_user(alice)
        mcp = await m.team_status()
    assert mcp == rest
    assert len(mcp["stuck"]) == 1
    assert mcp["cycle_progress"]["done"] == 1


async def test_stuck_days_helper_uses_team_days(alice):
    t = await _created(alice, "wip", MONDAY, status="IN_PROGRESS", assignees=(alice,))
    with _travel(datetime(2026, 11, 12, 21, 30, tzinfo=UTC)):  # Fri 00:30 Moscow
        async with SessionLocal() as db:
            ticket = await db.get(Ticket, t)
            days = await team_query_service._stuck_days(db, [ticket])
    assert days == {t: 4}
