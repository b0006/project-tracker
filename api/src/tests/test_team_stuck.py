"""Stuck tickets and cycle progress in the team status (DASH-03, DASH-04; D-15, D-16).

Time is pinned (ADR 0013). Week 2026-W46 runs Monday 2026-11-09 to Friday 2026-11-13; "today" is
Friday 2026-11-13 Moscow time. Stuck = IN_PROGRESS / IN_REVIEW / BLOCKED and the latest status
change (or the creation, when there is none) STUCK_AFTER_DAYS or more Moscow calendar days ago.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from src import mcp_server as m
from src.core.config import Settings, settings
from src.core.db import SessionLocal
from src.models import Ticket
from src.schemas.team import stuck_ticket
from src.services import daily_service, team_query_service, ticket_service

from .test_team_status import FRIDAY, _rest, _status, _ticket, _travel


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


MONDAY = datetime(2026, 11, 9, 9, tzinfo=UTC)
TUESDAY = datetime(2026, 11, 10, 9, tzinfo=UTC)
TUESDAY_2330_MSK = datetime(2026, 11, 10, 20, 30, tzinfo=UTC)
WEDNESDAY = datetime(2026, 11, 11, 9, tzinfo=UTC)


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


async def _blocker(user, at: datetime, text: str, *, section: str = "blocker") -> None:
    """`user` saves their daily of `at`'s team day with `text` in one section."""
    texts = {"progress": None, "blocker": None, "help_": None}
    texts[section if section != "help" else "help_"] = text
    async with SessionLocal() as db:
        await daily_service.save_my_post(db, actor=user, revision=None, now=at, **texts)
        await db.commit()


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
