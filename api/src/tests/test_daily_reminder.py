"""The 13:00 daily reminder end to end (FLOW-03; D-16): on a weekday once `DAILY_DUE_TIME` has
passed in `TEAM_TZ`, `scheduler.run_due` puts one event-less `daily_reminder` bell notice (link
`/daily`) in front of each active member with no daily post that day, once per team day.

Time is pinned with time-machine (ADR 0013) and `now` is passed explicitly. Moscow is UTC+3 all
year: Tuesday 2026-11-10 13:00 Moscow is 10:00 UTC, and the team day turns at 21:00 UTC.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta

import pytest
import time_machine
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import DailyPost, Notification, ScheduledRun, User
from src.services import notification_service, user_service
from src.services.notification_service import DAILY_REMINDER
from src.worker import scheduler

TUESDAY = date(2026, 11, 10)
TUESDAY_1259 = datetime(2026, 11, 10, 9, 59, tzinfo=UTC)  # 12:59 Moscow
TUESDAY_1300 = datetime(2026, 11, 10, 10, tzinfo=UTC)  # 13:00 Moscow
TUESDAY_1301 = datetime(2026, 11, 10, 10, 1, tzinfo=UTC)  # 13:01 Moscow


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _run(now: datetime) -> list[scheduler.RunOutcome]:
    """The reminder job's outcomes (the other jobs run beside it and are tested elsewhere)."""
    with _travel(now):
        outcomes = await scheduler.run_due(SessionLocal, now=now, stop=asyncio.Event())
    return [o for o in outcomes if o.job == "daily_reminder"]


async def _reminders() -> list[Notification]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(Notification)
            .where(Notification.reason == "daily_reminder")
            .order_by(Notification.id)
        )
        return list(rows.scalars().all())


async def _post(user: User, day: date, at: datetime) -> None:
    async with SessionLocal() as db:
        db.add(
            DailyPost(user_id=user.id, day=day, progress_md="UL-1", created_at=at, updated_at=at)
        )
        await db.commit()


async def test_tracer_unposted_members_get_one_reminder_after_13(alice, bob, lead):
    await _post(alice, TUESDAY, datetime(2026, 11, 10, 6, tzinfo=UTC))

    outcomes = await _run(TUESDAY_1301)
    assert [(o.period_key, o.status) for o in outcomes] == [(TUESDAY.isoformat(), "done")]
    # bob has no post; alice posted and the lead is never reminded.
    reminders = await _reminders()
    assert [(n.user_id, n.event_id, n.link) for n in reminders] == [(bob.id, None, "/daily")]

    # The period is claimed: a second run the same day sends nothing more.
    assert await _run(TUESDAY_1301.replace(minute=30)) == []
    assert len(await _reminders()) == 1


# ── When the reminder is due (D-16): weekdays, from DAILY_DUE_TIME, today only ─────────────


async def _keys(now: datetime) -> list[str]:
    async with SessionLocal() as db:
        return await scheduler._daily_reminder_keys(db, now)


async def test_due_from_13_00_team_time_never_before(alice):
    assert await _keys(TUESDAY_1259) == []
    assert await _run(TUESDAY_1259) == []
    assert await _reminders() == []

    assert await _keys(TUESDAY_1300) == [TUESDAY.isoformat()]
    outcomes = await _run(TUESDAY_1300)
    assert [(o.period_key, o.status) for o in outcomes] == [(TUESDAY.isoformat(), "done")]
    assert [n.user_id for n in await _reminders()] == [alice.id]


async def test_the_team_day_turns_at_midnight_team_time():
    # Tuesday 21:30 UTC is Wednesday 00:30 Moscow: a new team day, long before its 13:00.
    assert await _keys(datetime(2026, 11, 10, 21, 30, tzinfo=UTC)) == []
    # Tuesday 20:59 UTC is still Tuesday 23:59 Moscow: Tuesday's period.
    assert await _keys(datetime(2026, 11, 10, 20, 59, tzinfo=UTC)) == [TUESDAY.isoformat()]


@pytest.mark.parametrize(
    "now",
    [
        datetime(2026, 11, 14, 10, 1, tzinfo=UTC),  # Saturday 13:01 Moscow
        datetime(2026, 11, 14, 17, tzinfo=UTC),  # Saturday 20:00 Moscow
        datetime(2026, 11, 15, 12, tzinfo=UTC),  # Sunday 15:00 Moscow
    ],
)
async def test_never_at_the_weekend(alice, now):
    assert await _keys(now) == []
    assert await _run(now) == []
    assert await _reminders() == []


async def test_switched_off_sends_nothing(alice, monkeypatch):
    monkeypatch.setattr(settings, "DAILY_REMINDER_ENABLED", False)
    afternoon = datetime(2026, 11, 10, 12, tzinfo=UTC)  # Tuesday 15:00 Moscow
    # The off switch is the job's `enabled`, which `run_due` checks before the periods.
    assert scheduler.JOBS["daily_reminder"].enabled(None) is False
    assert await _run(afternoon) == []
    assert await _reminders() == []


async def test_a_late_worker_catches_up_once_the_same_day(alice, bob):
    # The worker was down all morning and first runs at 17:00 Moscow.
    first = await _run(datetime(2026, 11, 10, 14, tzinfo=UTC))
    assert [(o.period_key, o.status) for o in first] == [(TUESDAY.isoformat(), "done")]
    assert sorted(n.user_id for n in await _reminders()) == sorted([alice.id, bob.id])

    # 18:00 Moscow: the period is claimed, nothing new.
    assert await _run(datetime(2026, 11, 10, 15, tzinfo=UTC)) == []
    assert len(await _reminders()) == 2
    async with SessionLocal() as db:
        runs = (
            (await db.execute(select(ScheduledRun).where(ScheduledRun.job == "daily_reminder")))
            .scalars()
            .all()
        )
    assert [(r.period_key, r.status, r.attempts) for r in runs] == [
        (TUESDAY.isoformat(), "done", 1)
    ]


async def test_a_failed_earlier_day_is_never_rerun_and_a_stale_key_does_nothing(alice):
    monday = TUESDAY - timedelta(days=1)
    monday_end = datetime(2026, 11, 9, 10, 1, tzinfo=UTC)
    async with SessionLocal() as db:
        db.add(
            ScheduledRun(
                job="daily_reminder",
                period_key=monday.isoformat(),
                status="failed",
                attempts=1,
                started_at=monday_end,
                finished_at=monday_end,
                error="boom",
            )
        )
        await db.commit()

    outcomes = await _run(TUESDAY_1301)
    # Only today's period runs; Monday's failed row is left exactly as it was.
    assert [o.period_key for o in outcomes] == [TUESDAY.isoformat()]
    async with SessionLocal() as db:
        row = (
            await db.execute(
                select(ScheduledRun).where(
                    ScheduledRun.job == "daily_reminder",
                    ScheduledRun.period_key == monday.isoformat(),
                )
            )
        ).scalar_one()
    assert (row.status, row.attempts) == ("failed", 1)
    assert len(await _reminders()) == 1

    # Called with Monday's key on Tuesday (a stale period), the job writes nothing.
    async with SessionLocal() as db:
        await scheduler._run_daily_reminder(db, period_key=monday.isoformat(), now=TUESDAY_1301)
        await db.commit()
    assert len(await _reminders()) == 1


# ── Who is reminded (D-16): active roster members with no post that day ───────────────────


async def test_leads_deactivated_members_and_the_system_user_are_never_reminded(
    alice, bob, lead, mk_user
):
    gone = await mk_user("gone", "Gone")
    async with SessionLocal() as db:
        (await db.get(User, gone.id)).is_active = False
        system = await user_service.github_system_user(db)
        await db.commit()
    # bob posted yesterday, not today: still reminded.
    await _post(bob, TUESDAY - timedelta(days=1), datetime(2026, 11, 9, 6, tzinfo=UTC))

    await _run(TUESDAY_1301)

    reminded = {n.user_id for n in await _reminders()}
    assert reminded == {alice.id, bob.id}
    assert not {lead.id, gone.id, system.id} & reminded


async def test_posting_after_the_reminder_keeps_the_notice(alice):
    await _run(TUESDAY_1301)
    await _post(alice, TUESDAY, datetime(2026, 11, 10, 10, 30, tzinfo=UTC))
    assert [n.user_id for n in await _reminders()] == [alice.id]


async def test_only_members_without_a_post_are_reminded(alice, bob, carol):
    await _post(alice, TUESDAY, datetime(2026, 11, 10, 6, tzinfo=UTC))
    await _post(carol, TUESDAY, datetime(2026, 11, 10, 10, tzinfo=UTC))  # posted at 13:00 sharp
    await _run(TUESDAY_1301)
    assert [n.user_id for n in await _reminders()] == [bob.id]


# ── The reason itself: allowed without an event, nothing else is ──────────────────────────


async def test_notify_user_sends_daily_reminder_and_still_refuses_other_reasons(alice):
    async with SessionLocal() as db:
        note = await notification_service.notify_user(
            db, user_id=alice.id, reason=DAILY_REMINDER, link="/daily"
        )
        await db.commit()
        assert (note.event_id, note.reason, note.link) == (None, "daily_reminder", "/daily")
    async with SessionLocal() as db:
        with pytest.raises(ValueError, match="watching"):
            await notification_service.notify_user(
                db, user_id=alice.id, reason="watching", link="/daily"
            )


async def test_the_test_db_check_accepts_an_eventless_daily_reminder_only(alice):
    insert = text(
        "INSERT INTO notifications (user_id, event_id, reason, link, created_at) "
        "VALUES (:u, NULL, :r, '/daily', CURRENT_TIMESTAMP)"
    )
    async with SessionLocal() as db:
        await db.execute(insert, {"u": alice.id, "r": "daily_reminder"})
        await db.commit()
    async with SessionLocal() as db:
        with pytest.raises(IntegrityError, match="CHECK"):
            await db.execute(insert, {"u": alice.id, "r": "watching"})
        await db.rollback()
    assert [n.reason for n in await _reminders()] == ["daily_reminder"]
