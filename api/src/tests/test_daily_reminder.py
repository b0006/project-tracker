"""The 13:00 daily reminder end to end (FLOW-03; D-16): on a weekday once `DAILY_DUE_TIME` has
passed in `TEAM_TZ`, `scheduler.run_due` puts one event-less `daily_reminder` bell notice (link
`/daily`) in front of each active member with no daily post that day, once per team day.

Time is pinned with time-machine (ADR 0013) and `now` is passed explicitly. Moscow is UTC+3 all
year: Tuesday 2026-11-10 13:00 Moscow is 10:00 UTC, and the team day turns at 21:00 UTC.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime

import time_machine
from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import DailyPost, Notification, User
from src.worker import scheduler

TUESDAY = date(2026, 11, 10)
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
