"""The meeting notices end to end (CAL-05; D-11, D-20, D-21, D-25, D-33, A4, A5, A18, A19): the
worker's minute `meeting_notify` job turns `meeting_changes` into bell notices, once, a minute
after the last change, for the meeting's attendees but never the actor.

Time is pinned with time-machine (ADR 0013) and `now` is passed explicitly. Moscow is UTC+3 all
year: the weekly Thursday 20:00 Moscow sync is 17:00Z, first on Thursday 2026-11-12.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from typing import Any

import time_machine
from sqlalchemy import func, select

from src.core.db import SessionLocal
from src.models import (
    MeetingChange,
    MeetingNotice,
    MeetingNotifyCursor,
    Notification,
    ScheduledRun,
    User,
)
from src.services import meeting_service
from src.services.notification_service import (
    MEETING_CANCELLED,
    MEETING_CHANGED,
    MEETING_CREATED,
)
from src.worker import scheduler

MONDAY = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)  # 12:00 Moscow
NOV_12 = date(2026, 11, 12)

SYNC: dict[str, Any] = {
    "title": "Thursday sync",
    "kind": "sync",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-12T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
}

MEETING_REASONS = (MEETING_CREATED, MEETING_CHANGED, MEETING_CANCELLED)


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _run(now: datetime) -> list[scheduler.RunOutcome]:
    """The notify job's outcomes (the other jobs run beside it and are tested elsewhere)."""
    with _travel(now):
        outcomes = await scheduler.run_due(SessionLocal, now=now, stop=asyncio.Event())
    return [o for o in outcomes if o.job == "meeting_notify"]


async def _user(username: str, *, active: bool = True, system: bool = False) -> User:
    async with SessionLocal() as db:
        u = User(
            username=username,
            name=username.title(),
            password_hash="x",
            is_active=active,
            is_system=system,
            role="member",
        )
        db.add(u)
        await db.commit()
        await db.refresh(u)
        return u


async def _create(lead: User, at: datetime, **overrides: Any) -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        with _travel(at):
            meeting = await meeting_service.create_meeting(
                db, actor=actor, data={**SYNC, **overrides}, now=at
            )
        await db.commit()
        return meeting.id


async def _notices(*reasons: str) -> list[Notification]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(Notification)
            .where(Notification.reason.in_(reasons or MEETING_REASONS))
            .order_by(Notification.id)
        )
        return list(rows.scalars())


async def _count(model) -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def test_tracer_created_meeting_notifies_each_attendee_once(lead, alice, bob):
    system = await _user("github", system=True)
    gone = await _user("gone", active=False)
    meeting_id = await _create(lead, MONDAY)

    # 30 s later the burst is still within the debounce: nothing yet.
    assert [o.status for o in await _run(MONDAY + timedelta(seconds=30))] == ["done"]
    assert await _notices() == []

    assert [o.status for o in await _run(MONDAY + timedelta(seconds=61))] == ["done"]
    notes = await _notices()
    assert sorted(n.user_id for n in notes) == sorted([alice.id, bob.id])
    for n in notes:
        assert (n.reason, n.event_id, n.meeting_id) == (MEETING_CREATED, None, meeting_id)
        assert n.link == f"/meetings?occ={meeting_id}:2026-11-12"
        assert n.payload_json == {
            "scope": "series",
            "occurrence_date": "2026-11-12",
            "start": "2026-11-12T17:00:00Z",
            "old_start": None,
            "title": "Thursday sync",
            "recurrence": "weekly",
        }
    recipients = {n.user_id for n in notes}
    assert not recipients & {lead.id, system.id, gone.id}

    # Again in the same minute (the claim holds) and in the next one (the cursor moved on).
    assert await _run(MONDAY + timedelta(seconds=62)) == []
    assert [o.status for o in await _run(MONDAY + timedelta(seconds=121))] == ["done"]
    assert len(await _notices()) == 2
    assert await _count(MeetingNotice) == 2

    async with SessionLocal() as db:
        runs = (
            await db.execute(
                select(ScheduledRun.period_key)
                .where(ScheduledRun.job == "meeting_notify")
                .order_by(ScheduledRun.period_key)
            )
        ).scalars()
        assert list(runs) == ["2026-11-09T09:00Z", "2026-11-09T09:01Z", "2026-11-09T09:02Z"]
        cursor = await db.get(MeetingNotifyCursor, meeting_id)
        last = (await db.execute(select(func.max(MeetingChange.id)))).scalar_one()
        assert cursor is not None and cursor.last_change_id == last
