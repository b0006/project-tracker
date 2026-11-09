"""The Friday job end to end (REP-05; D-04, D-05, D-06): `scheduler.run_due` at Friday 15:00 MSK
drafts every member's report and puts exactly one reminder in the bell of each member who has not
submitted, once per period, with a catch-up for the previous week only.

Time is pinned with time-machine (ADR 0013) and `now` is passed explicitly. Week 2026-W46 runs
2026-11-08 21:00 UTC → 2026-11-15 21:00 UTC; its Friday 15:00 MSK is 2026-11-13 12:00 UTC.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
import time_machine
from sqlalchemy import select, text

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import Cycle, Notification, ScheduledRun, User, WeeklyReport
from src.services import cycle_service, report_service, user_service
from src.worker import scheduler

from .test_reports import NO, _body, _open, _travel

WEDNESDAY_W45 = datetime(2026, 11, 4, 12, tzinfo=UTC)
WEDNESDAY_W46 = datetime(2026, 11, 11, 9, tzinfo=UTC)
JUST_BEFORE = datetime(2026, 11, 13, 11, 59, 59, tzinfo=UTC)  # Friday 14:59:59 MSK
FRIDAY_DUE = datetime(2026, 11, 13, 12, tzinfo=UTC)  # Friday 15:00:00 MSK
FRIDAY_LATER = datetime(2026, 11, 13, 12, 30, tzinfo=UTC)
MONDAY_W47 = datetime(2026, 11, 16, 7, tzinfo=UTC)  # 10:00 MSK


@pytest.fixture(autouse=True)
def _no_daily_reminder(monkeypatch):
    """Friday 15:00 is past 13:00 too: the daily reminder (tested in `test_daily_reminder.py`)
    would add its own bell notices beside the report reminders these tests count."""
    monkeypatch.setattr(settings, "DAILY_REMINDER_ENABLED", False)


async def _run(now: datetime) -> list[scheduler.RunOutcome]:
    """The Friday job's outcomes (the daily `prune` job runs beside it and is tested elsewhere)."""
    with _travel(now):
        outcomes = await scheduler.run_due(SessionLocal, now=now, stop=asyncio.Event())
    return [o for o in outcomes if o.job == "friday_drafts"]


async def _reminders() -> list[Notification]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(Notification)
            .where(Notification.reason == "report_reminder")
            .order_by(Notification.id)
        )
        return list(rows.scalars().all())


async def _drafts() -> dict[int, WeeklyReport]:
    async with SessionLocal() as db:
        rows = (await db.execute(select(WeeklyReport))).scalars().all()
        return {r.user_id: r for r in rows}


async def _runs() -> list[ScheduledRun]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(ScheduledRun)
            .where(ScheduledRun.job == "friday_drafts")
            .order_by(ScheduledRun.id)
        )
        return list(rows.scalars().all())


async def _ensure_week(now: datetime) -> None:
    with _travel(now):
        async with SessionLocal() as db:
            await cycle_service.ensure_current(db, now)
            await db.commit()


async def _system_user() -> User:
    async with SessionLocal() as db:
        user = await user_service.github_system_user(db)
        await db.commit()
        return user


async def _submit(client, auth: dict) -> None:
    report = await _open(client, auth)
    r = await client.post(
        f"/api/v1/reports/{report['id']}/submit",
        json=_body(report, problems=NO, confirm=True),
        headers=auth,
    )
    assert r.status_code == 200, r.text


def test_friday_due_at_is_15_00_moscow_in_utc():
    cycle = Cycle(iso_year=2026, iso_week=46)
    assert scheduler.friday_due_at(cycle) == FRIDAY_DUE


async def test_friday_job_drafts_and_reminds_each_member_once(
    client, alice, bob, carol, lead, login
):
    github = await _system_user()
    with _travel(WEDNESDAY_W46):
        await _submit(client, await login(client, carol.username))

    assert await _run(JUST_BEFORE) == []
    assert await _reminders() == []
    assert set(await _drafts()) == {carol.id}
    assert await _runs() == []

    outcomes = await _run(FRIDAY_DUE)
    assert [(o.job, o.period_key, o.status) for o in outcomes] == [
        ("friday_drafts", "2026-W46", "done")
    ]
    # alice and bob get drafts (carol had hers); the lead and the system user get none.
    assert set(await _drafts()) == {alice.id, bob.id, carol.id}
    reminders = await _reminders()
    assert sorted(n.user_id for n in reminders) == sorted([alice.id, bob.id])
    assert {(n.event_id, n.link) for n in reminders} == {(None, "/report")}
    assert lead.id not in {n.user_id for n in reminders}
    assert github.id not in {n.user_id for n in reminders}

    (run,) = await _runs()
    assert (run.job, run.period_key, run.status, run.attempts, run.error) == (
        "friday_drafts",
        "2026-W46",
        "done",
        1,
        None,
    )

    # The bell REST shows the reminder and marks it read.
    with _travel(FRIDAY_DUE + timedelta(minutes=1)):
        alice_auth = await login(client, alice.username)
        rows = (await client.get("/api/v1/notifications", headers=alice_auth)).json()
        assert len(rows) == 1
        assert rows[0]["event"] is None
        assert rows[0]["link"] == "/report"
        assert rows[0]["reason"] == "report_reminder"
        r = await client.post(
            "/api/v1/notifications/read", json={"ids": [rows[0]["id"]]}, headers=alice_auth
        )
        assert r.status_code == 204
        count = await client.get("/api/v1/notifications/unread-count", headers=alice_auth)
        assert count.json()["count"] == 0

    # Again in the same period, later the same day, or after a restart: nothing new.
    assert await _run(FRIDAY_DUE) == []
    assert await _run(FRIDAY_LATER) == []
    assert len(await _reminders()) == 2
    assert len(await _runs()) == 1


async def test_a_system_user_row_is_never_reminded(alice, mk_user):
    sys_like = await mk_user("robot", "Robot")
    async with SessionLocal() as db:
        (await db.get(User, sys_like.id)).is_system = True
        await db.commit()

    await _run(FRIDAY_DUE)
    assert [n.user_id for n in await _reminders()] == [alice.id]
    assert set(await _drafts()) == {alice.id}


async def test_an_existing_draft_is_not_overwritten(client, alice, bob, login):
    with _travel(WEDNESDAY_W46):
        bob_auth = await login(client, bob.username)
        draft = await _open(client, bob_auth)
        r = await client.put(
            f"/api/v1/reports/{draft['id']}",
            json=_body(draft, problems="Bob's own words"),
            headers=bob_auth,
        )
        assert r.status_code == 200, r.text
    before = (await _drafts())[bob.id]

    await _run(FRIDAY_DUE)
    after = (await _drafts())[bob.id]
    assert (after.id, after.revision, after.problems_text) == (
        before.id,
        before.revision,
        "Bob's own words",
    )
    # bob has not submitted, so he is still reminded.
    assert sorted(n.user_id for n in await _reminders()) == sorted([alice.id, bob.id])


async def test_a_failing_run_rolls_back_and_retries_at_most_three_times(
    alice, bob, monkeypatch: pytest.MonkeyPatch
):
    real = report_service.create_missing_drafts

    async def boom(db, **kwargs):
        await real(db, **kwargs)  # drafts are written, then the run fails
        raise RuntimeError("draft generation exploded")

    monkeypatch.setattr(report_service, "create_missing_drafts", boom)

    async def attempt(now: datetime) -> list[scheduler.RunOutcome]:
        outcomes = await _run(now)
        assert await _drafts() == {}  # rolled back with the claim
        assert await _reminders() == []
        return outcomes

    first = await attempt(FRIDAY_DUE)
    assert [o.status for o in first] == ["failed"]
    assert "draft generation exploded" in (first[0].error or "")
    (run,) = await _runs()
    assert (run.status, run.attempts) == ("failed", 1)
    assert "draft generation exploded" in (run.error or "")
    assert run.finished_at == FRIDAY_DUE

    # Not before 60 s have passed.
    assert await attempt(FRIDAY_DUE + timedelta(seconds=59)) == []
    assert (await _runs())[0].attempts == 1

    second = await attempt(FRIDAY_DUE + timedelta(seconds=60))
    assert [o.status for o in second] == ["failed"]
    assert (await _runs())[0].attempts == 2

    third = await attempt(FRIDAY_DUE + timedelta(seconds=200))
    assert [o.status for o in third] == ["failed"]
    (run,) = await _runs()
    assert (run.status, run.attempts) == ("failed", 3)

    # No fourth attempt, however long we wait.
    assert await attempt(FRIDAY_DUE + timedelta(hours=1)) == []
    assert (await _runs())[0].attempts == 3


async def test_a_retry_that_succeeds_ends_done(alice, monkeypatch: pytest.MonkeyPatch):
    real = report_service.create_missing_drafts

    async def boom(db, **kwargs):
        raise RuntimeError("transient")

    monkeypatch.setattr(report_service, "create_missing_drafts", boom)
    await _run(FRIDAY_DUE)
    monkeypatch.setattr(report_service, "create_missing_drafts", real)

    outcomes = await _run(FRIDAY_DUE + timedelta(minutes=2))
    assert [o.status for o in outcomes] == ["done"]
    (run,) = await _runs()
    assert (run.status, run.attempts, run.error) == ("done", 2, None)
    assert [n.user_id for n in await _reminders()] == [alice.id]
    assert await _run(FRIDAY_DUE + timedelta(minutes=5)) == []


async def test_monday_catch_up_runs_last_week_once_and_never_older(alice, lead):
    await _ensure_week(WEDNESDAY_W45)  # W45 exists (closed later), never caught up
    await _ensure_week(WEDNESDAY_W46)

    outcomes = await _run(MONDAY_W47)
    assert [(o.period_key, o.status) for o in outcomes] == [("2026-W46", "done")]
    (reminder,) = await _reminders()
    assert (reminder.user_id, reminder.link) == (alice.id, "/report?cycle=2026-W46")
    async with SessionLocal() as db:
        (draft,) = (await db.execute(select(WeeklyReport))).scalars().all()
        cycle = await db.get(Cycle, draft.cycle_id)
        assert cycle is not None and cycle.key == "2026-W46"

    assert await _run(MONDAY_W47 + timedelta(hours=3)) == []
    assert [r.period_key for r in await _runs()] == ["2026-W46"]


async def test_stop_is_checked_before_any_unit(alice):
    stop = asyncio.Event()
    stop.set()
    with _travel(FRIDAY_DUE):
        assert await scheduler.run_due(SessionLocal, now=FRIDAY_DUE, stop=stop) == []
    assert await _runs() == []


# ── WR-07 / IN-03: the real finish instant and a sanitised error ────────────────────────────

SECRET_TEXT = "draft text that must not reach the jobs view"


def _fake_job(kind: str, run) -> scheduler.Job:
    async def periods(_db, _now):
        return ["p1"]

    return scheduler.Job(name="fake_job", kind=kind, run=run, periods=periods)


async def _fake_run() -> ScheduledRun:
    async with SessionLocal() as db:
        return (
            await db.execute(select(ScheduledRun).where(ScheduledRun.job == "fake_job"))
        ).scalar_one()


@pytest.mark.parametrize("kind", ["db", "network"])
async def test_a_long_failed_run_records_its_real_finish_and_waits_before_retrying(
    kind: str, monkeypatch: pytest.MonkeyPatch
):
    """WR-07: `finished_at` was the tick's start, so a 10-minute run that failed was retried on
    the very next tick and could burn all three attempts at once. IN-03: the stored error is the
    inbox's sanitised line, never `repr(exc)` with the SQL parameters."""
    took = timedelta(minutes=10)
    travel = time_machine.travel(FRIDAY_DUE, tick=False)
    traveller = travel.start()
    try:

        async def slow_failure(first, **_kwargs):
            traveller.shift(took)  # the run takes ten minutes, then fails in the database
            if kind == "db":
                await first.execute(text("SELECT :draft + no_such_column"), {"draft": SECRET_TEXT})
            async with SessionLocal() as db:
                await db.execute(text("SELECT :draft + no_such_column"), {"draft": SECRET_TEXT})

        monkeypatch.setattr(scheduler, "JOBS", {"fake_job": _fake_job(kind, slow_failure)})
        (outcome,) = await scheduler.run_due(SessionLocal, now=FRIDAY_DUE, stop=asyncio.Event())
        assert outcome.status == "failed"
        run = await _fake_run()
        assert (run.status, run.attempts) == ("failed", 1)
        assert run.started_at == FRIDAY_DUE
        assert run.finished_at == FRIDAY_DUE + took
        assert run.error is not None and outcome.error == run.error
        assert "OperationalError" in run.error and "no_such_column" in run.error
        assert SECRET_TEXT not in run.error and "parameters" not in run.error

        # The retry waits RETRY_AFTER from the end of the run, not from its start.
        soon = FRIDAY_DUE + took + timedelta(seconds=30)
        traveller.move_to(soon)
        assert await scheduler.run_due(SessionLocal, now=soon, stop=asyncio.Event()) == []
        assert (await _fake_run()).attempts == 1
        later = FRIDAY_DUE + took + scheduler.RETRY_AFTER
        traveller.move_to(later)
        (again,) = await scheduler.run_due(SessionLocal, now=later, stop=asyncio.Event())
        assert again.status == "failed"
        assert (await _fake_run()).attempts == 2
    finally:
        travel.stop()


async def test_a_network_run_that_succeeds_records_its_real_finish(monkeypatch):
    took = timedelta(minutes=7)
    travel = time_machine.travel(FRIDAY_DUE, tick=False)
    traveller = travel.start()
    try:

        async def slow(_factory, **_kwargs):
            traveller.shift(took)

        monkeypatch.setattr(scheduler, "JOBS", {"fake_job": _fake_job("network", slow)})
        (outcome,) = await scheduler.run_due(SessionLocal, now=FRIDAY_DUE, stop=asyncio.Event())
        assert outcome.status == "done"
        run = await _fake_run()
        assert (run.started_at, run.finished_at) == (FRIDAY_DUE, FRIDAY_DUE + took)
    finally:
        travel.stop()
