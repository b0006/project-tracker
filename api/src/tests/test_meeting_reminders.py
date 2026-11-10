"""The meeting reminders and RSVP alerts end to end (CAL-05, CAL-04; D-18, D-20, D-23, D-25, A4,
A6): the worker's minute `meeting_notify` job reminds each attendee 24 h and 15 min before an
occurrence, once per lead and start, and tells the organizer when someone can't make it.

Time is pinned with time-machine (ADR 0013) and `now` is passed explicitly. Moscow is UTC+3 all
year: the weekly Thursday 20:00 Moscow retro is 17:00Z, first on Thursday 2026-11-12.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from typing import Any

import time_machine
from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import Notification, User
from src.services import meeting_notify_service, meeting_service
from src.services.notification_service import MEETING_REMINDER
from src.worker import scheduler

MONDAY = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)  # 12:00 Moscow
NOV_12 = date(2026, 11, 12)
S = datetime(2026, 11, 12, 17, 0, tzinfo=UTC)  # the first retro's start

RETRO: dict[str, Any] = {
    "title": "Retro",
    "kind": "retro",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-12T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
}


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _run(now: datetime) -> list[scheduler.RunOutcome]:
    """The notify job's outcomes (the other jobs run beside it and are tested elsewhere)."""
    with _travel(now):
        outcomes = await scheduler.run_due(SessionLocal, now=now, stop=asyncio.Event())
    return [o for o in outcomes if o.job == "meeting_notify"]


async def _create(lead: User, at: datetime = MONDAY, **overrides: Any) -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        with _travel(at):
            meeting = await meeting_service.create_meeting(
                db, actor=actor, data={**RETRO, **overrides}, now=at
            )
        await db.commit()
        return meeting.id


async def _notices(*reasons: str, user: User | None = None) -> list[Notification]:
    async with SessionLocal() as db:
        stmt = (
            select(Notification).where(Notification.reason.in_(reasons)).order_by(Notification.id)
        )
        if user is not None:
            stmt = stmt.where(Notification.user_id == user.id)
        return list((await db.execute(stmt)).scalars())


async def _reminders(user: User) -> list[str]:
    """The leads of `user`'s reminders, oldest first."""
    return [n.payload_json["lead"] for n in await _notices(MEETING_REMINDER, user=user)]


async def test_tracer_attendee_gets_the_15_minute_reminder_once(lead, alice):
    meeting_id = await _create(lead)

    assert [o.status for o in await _run(S - timedelta(minutes=16))] == ["done"]
    assert "15m" not in await _reminders(alice)

    assert [o.status for o in await _run(S - timedelta(minutes=15))] == ["done"]
    fifteen = [
        n for n in await _notices(MEETING_REMINDER, user=alice) if n.payload_json["lead"] == "15m"
    ]
    assert len(fifteen) == 1
    (note,) = fifteen
    assert (note.event_id, note.meeting_id) == (None, meeting_id)
    assert note.link == f"/meetings?occ={meeting_id}:2026-11-12"
    assert note.payload_json == {
        "scope": "occurrence",
        "occurrence_date": "2026-11-12",
        "start": "2026-11-12T17:00:00Z",
        "lead": "15m",
        "title": "Retro",
    }

    for at in (S - timedelta(minutes=14), S - timedelta(minutes=1), S):
        assert [o.status for o in await _run(at)] == ["done"]
    assert (await _reminders(alice)).count("15m") == 1
    before = len(await _notices(MEETING_REMINDER))
    assert [o.status for o in await _run(S + timedelta(minutes=1))] == ["done"]
    assert len(await _notices(MEETING_REMINDER)) == before


async def _notify(at: datetime) -> meeting_notify_service.NotifyResult:
    """One run of the notify service at `at`, committed like the job's transaction."""
    async with SessionLocal() as db:
        with _travel(at):
            result = await meeting_notify_service.run(db, now=at)
        await db.commit()
    return result
