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
from sqlalchemy import event, func, select

from src.core import recurrence
from src.core.db import SessionLocal, engine
from src.models import MeetingNotice, Notification, User
from src.services import meeting_notify_service, meeting_service
from src.services.notification_service import MEETING_REMINDER, MEETING_RSVP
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


# ── Reminders (Task 2): 24 h, catch-up, switches, answers, skips, moves, scan budget ─────────


async def _write(actor_user: User, at: datetime, fn, /, **kwargs: Any):
    async with SessionLocal() as db:
        actor = await db.get(User, actor_user.id)
        with _travel(at):
            out = await fn(db, actor=actor, now=at, **kwargs)
        await db.commit()
        return out


async def _rsvp(
    user: User, meeting_id: int, at: datetime, response: str, *, day: str = "2026-11-12", **kw: Any
) -> None:
    await _write(
        user,
        at,
        meeting_service.set_rsvp,
        meeting_id=meeting_id,
        date_raw=day,
        response=response,
        **kw,
    )


async def _set(user: User, **values: Any) -> None:
    async with SessionLocal() as db:
        row = await db.get(User, user.id)
        for name, value in values.items():
            setattr(row, name, value)
        await db.commit()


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


async def _ledger() -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(MeetingNotice))).scalar_one()


DAY = timedelta(hours=24)
QUARTER = timedelta(minutes=15)
MINUTE = timedelta(minutes=1)


async def test_the_24_hour_reminder_comes_once_a_day_before(lead, alice):
    meeting_id = await _create(lead)
    assert (await _notify(S - DAY - MINUTE)).reminders == 0
    assert await _reminders(alice) == []

    assert (await _notify(S - DAY)).reminders >= 1
    (note,) = await _notices(MEETING_REMINDER, user=alice)
    assert note.payload_json["lead"] == "24h"
    assert note.payload_json["start"] == "2026-11-12T17:00:00Z"
    assert note.link == f"/meetings?occ={meeting_id}:2026-11-12"

    assert (await _notify(S - DAY + timedelta(hours=1))).reminders == 0
    assert await _reminders(alice) == ["24h"]


async def test_after_downtime_the_24_hour_reminder_still_goes_out_before_the_15_minute_one(
    lead, alice
):
    await _create(lead)
    # The worker was down from S - 25 h until S - 3 h: the first run sends the day-before one.
    await _notify(S - DAY - timedelta(hours=1))
    assert await _reminders(alice) == []
    await _notify(S - timedelta(hours=3))
    assert await _reminders(alice) == ["24h"]
    await _notify(S - QUARTER)
    assert await _reminders(alice) == ["24h", "15m"]


async def test_after_downtime_into_the_last_quarter_hour_only_the_15_minute_one_goes_out(
    lead, alice
):
    await _create(lead)
    await _notify(S - timedelta(minutes=10))
    assert await _reminders(alice) == ["15m"]
    for at in (S - timedelta(minutes=9), S - MINUTE):
        await _notify(at)
    assert await _reminders(alice) == ["15m"]  # the 24 h one never follows


async def test_nothing_goes_out_once_the_occurrence_has_started(lead, alice):
    await _create(lead)
    assert (await _notify(S + MINUTE)).reminders == 0
    assert (await _notify(S + timedelta(minutes=30))).reminders == 0
    assert await _reminders(alice) == []


async def test_each_switch_turns_its_own_reminder_off(lead, alice, bob):
    await _create(lead)
    await _set(alice, meeting_remind_24h=False)
    await _set(bob, meeting_remind_15m=False)
    await _notify(S - DAY)
    await _notify(S - QUARTER)
    assert await _reminders(alice) == ["15m"]
    assert await _reminders(bob) == ["24h"]


async def test_cant_gets_no_reminder_maybe_and_going_get_both(lead, alice, bob, carol):
    meeting_id = await _create(lead)
    await _rsvp(alice, meeting_id, MONDAY, "cant", reason="At work")
    await _rsvp(bob, meeting_id, MONDAY, "maybe")
    await _rsvp(carol, meeting_id, MONDAY, "going")
    await _notify(S - DAY)
    await _notify(S - QUARTER)
    assert await _reminders(alice) == []
    assert await _reminders(bob) == ["24h", "15m"]
    assert await _reminders(carol) == ["24h", "15m"]

    # Next week's occurrence is a new date: alice's can't was for this one only.
    await _notify(S + 7 * DAY - QUARTER)
    assert await _reminders(alice) == ["15m"]


async def test_a_skipped_occurrence_and_a_cancelled_series_get_no_reminder(lead, alice):
    skipped = await _create(lead)
    cancelled = await _create(lead, title="Demo", kind="demo")
    await _write(
        lead,
        MONDAY,
        meeting_service.set_exception,
        meeting_id=skipped,
        date_raw="2026-11-12",
        action="skip",
    )
    await _write(lead, MONDAY, meeting_service.cancel_meeting, meeting_id=cancelled)
    for at in (S - DAY, S - QUARTER):
        assert (await _notify(at)).reminders == 0
    assert await _reminders(alice) == []
    # The skip is one date: the next week's occurrence of the skipped series is reminded.
    await _notify(S + 7 * DAY - QUARTER)
    assert [n.meeting_id for n in await _notices(MEETING_REMINDER, user=alice)] == [skipped]


async def test_the_system_user_and_an_inactive_user_get_no_reminder(lead, alice):
    system = await _user("github", system=True)
    gone = await _user("gone", active=False)
    meeting_id = await _create(lead)
    left = await _user("left")
    await _create(lead, title="1:1", kind="one_on_one", audience="selected", attendee_ids=[left.id])
    await _set(left, is_active=False)
    await _notify(S - DAY)
    await _notify(S - QUARTER)
    assert await _reminders(system) == []
    assert await _reminders(gone) == []
    assert await _reminders(left) == []
    assert await _reminders(alice) == ["24h", "15m"]
    assert {n.meeting_id for n in await _notices(MEETING_REMINDER)} == {meeting_id}


async def test_a_moved_occurrence_is_reminded_at_its_new_start_and_never_at_the_old_one(
    lead, alice
):
    meeting_id = await _create(lead)
    await _notify(S - DAY)
    assert await _reminders(alice) == ["24h"]

    await _write(
        lead,
        S - timedelta(hours=23),
        meeting_service.set_exception,
        meeting_id=meeting_id,
        date_raw="2026-11-12",
        action="move",
        start_local="2026-11-13T20:00",
    )
    for at in (S - QUARTER, S - MINUTE):
        await _notify(at)
    assert await _reminders(alice) == ["24h"]  # nothing at the old start

    new = S + DAY
    await _notify(new - DAY)
    await _notify(new - QUARTER)
    notes = await _notices(MEETING_REMINDER, user=alice)
    # R1 IN-01: the 24 h reminder is once per occurrence (the move is its own notice); the
    # 15-minute one follows the new start.
    assert [(n.payload_json["lead"], n.payload_json["start"]) for n in notes] == [
        ("24h", "2026-11-12T17:00:00Z"),
        ("15m", "2026-11-13T17:00:00Z"),
    ]
    # Still keyed by the original date: the link opens the same occurrence.
    assert {n.link for n in notes} == {f"/meetings?occ={meeting_id}:2026-11-12"}


async def test_a_move_inside_the_last_day_brings_no_second_24_hour_reminder(lead, alice):
    """R1 IN-01: moved by an hour after the 24 h reminder went out, the occurrence gets the
    `meeting_changed` notice and its 15-minute reminder at the new time, never another
    "tomorrow" reminder. A ledger row of the old `24h@<start>Z` variant counts too."""
    meeting_id = await _create(lead)
    second = await _create(lead, title="Second", start_local="2026-11-12T21:00")
    await _notify(S - DAY)
    await _notify(S - DAY + timedelta(hours=1))
    assert await _reminders(alice) == ["24h", "24h"]
    async with SessionLocal() as db:  # the second meeting's row as the job wrote it before
        row = (
            await db.execute(
                select(MeetingNotice).where(
                    MeetingNotice.meeting_id == second,
                    MeetingNotice.user_id == alice.id,
                    MeetingNotice.kind == MEETING_REMINDER,
                )
            )
        ).scalar_one()
        assert row.variant == "24h"
        row.variant = "24h@2026-11-12T18:00Z"
        await db.commit()
    for meeting, start_local in ((meeting_id, "2026-11-12T21:00"), (second, "2026-11-12T22:00")):
        await _write(
            lead,
            S - timedelta(hours=22, minutes=30),
            meeting_service.set_exception,
            meeting_id=meeting,
            date_raw="2026-11-12",
            action="move",
            start_local=start_local,
        )
    for at in (S - timedelta(hours=22), S + timedelta(hours=1) - QUARTER):
        await _notify(at)
    leads = [
        (n.meeting_id, n.payload_json["lead"]) for n in await _notices(MEETING_REMINDER, user=alice)
    ]
    assert sorted(leads) == sorted([(meeting_id, "24h"), (second, "24h"), (meeting_id, "15m")])


async def test_a_meeting_three_days_away_writes_no_ledger_row(lead, alice):
    await _create(lead)
    await _notify(MONDAY + MINUTE)  # the created notices (and their ledger rows) go out
    written = await _ledger()
    result = await _notify(S - 3 * DAY)
    assert result.reminders == 0
    assert await _ledger() == written


async def _reminder_queries(at: datetime) -> int:
    count = 0

    def _count_one(*_args, **_kwargs):
        nonlocal count
        count += 1

    async with SessionLocal() as db:
        event.listen(engine.sync_engine, "before_cursor_execute", _count_one)
        try:
            with _travel(at):
                await meeting_notify_service.reminders(db, now=at)
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", _count_one)
        await db.rollback()
    return count


async def test_the_reminder_scan_runs_a_bounded_number_of_queries(lead, alice):
    # alice is the only attendee and has both switches off: every batched read runs, nothing
    # is written, so the count is the reads alone.
    await _set(alice, meeting_remind_24h=False, meeting_remind_15m=False)
    picked = {"audience": "selected", "attendee_ids": [alice.id]}
    await _create(lead, **picked)
    one = await _reminder_queries(S - timedelta(hours=20))
    for i in range(9):
        await _create(lead, title=f"Sync {i}", start_local=f"2026-11-12T{10 + i}:00", **picked)
    ten = await _reminder_queries(S - timedelta(hours=20))
    assert one == ten
    assert one <= 8  # the seven batched reads (R1 IN-01: the 24 h ledger) and the BEGIN


async def test_the_reminder_scan_reads_only_the_next_24_hours_and_a_minute(
    lead, alice, monkeypatch
):
    await _create(lead)
    windows: list[tuple[datetime, datetime]] = []
    real = recurrence.expand

    def spy(rule, exceptions, *, start, end, **kw):
        windows.append((start, end))
        return real(rule, exceptions, start=start, end=end, **kw)

    monkeypatch.setattr(recurrence, "expand", spy)
    at = S - timedelta(hours=30)
    async with SessionLocal() as db:
        assert await meeting_notify_service.reminders(db, now=at) == 0
        await db.rollback()
    assert windows == [(at, at + timedelta(hours=24, minutes=1))]


# ── RSVP alerts (Task 3): the organizer hears once when someone can't make it ──────────────

T = MONDAY + timedelta(minutes=10)
SETTLED = timedelta(seconds=61)


async def _alerts(user: User) -> list[Notification]:
    return await _notices(MEETING_RSVP, user=user)


async def test_the_organizer_hears_once_when_someone_cant_make_it(lead, alice):
    meeting_id = await _create(lead)
    await _notify(MONDAY + SETTLED)  # the created notices
    await _rsvp(alice, meeting_id, T, "cant", reason="At work")

    assert (await _notify(T + timedelta(seconds=30))).rsvp_alerts == 0  # still settling
    result = await _notify(T + SETTLED)
    assert result.rsvp_alerts == 1
    (note,) = await _alerts(lead)
    assert (note.subject_user_id, note.meeting_id, note.event_id) == (alice.id, meeting_id, None)
    assert note.link == f"/meetings?occ={meeting_id}:2026-11-12"
    assert note.payload_json == {
        "scope": "occurrence",
        "occurrence_date": "2026-11-12",
        "start": "2026-11-12T17:00:00Z",
        "title": "Retro",
        "response": "cant",
        "reason": "At work",
    }
    assert await _alerts(alice) == []
    assert (await _notify(T + 2 * SETTLED)).rsvp_alerts == 0
    assert len(await _alerts(lead)) == 1


async def test_only_a_change_into_cant_alerts_and_a_repeat_never_does(lead, alice, bob):
    meeting_id = await _create(lead)
    # One burst: alice going -> cant (one alert), bob cant -> going (none).
    await _rsvp(alice, meeting_id, T, "going")
    await _rsvp(bob, meeting_id, T, "cant")
    await _rsvp(alice, meeting_id, T + timedelta(seconds=10), "cant", reason="Sick")
    await _rsvp(bob, meeting_id, T + timedelta(seconds=10), "going")
    await _notify(T + timedelta(seconds=10) + SETTLED)
    assert [(n.subject_user_id, n.payload_json["reason"]) for n in await _alerts(lead)] == [
        (alice.id, "Sick")
    ]

    # alice changes her mind and back: a second can't for the same occurrence is not re-alerted.
    later = T + timedelta(minutes=10)
    await _rsvp(alice, meeting_id, later, "going")
    await _notify(later + SETTLED)
    await _rsvp(alice, meeting_id, later + timedelta(minutes=5), "cant")
    await _notify(later + timedelta(minutes=5) + SETTLED)
    # Answering maybe is not can't either.
    await _rsvp(bob, meeting_id, later + timedelta(minutes=5), "maybe")
    await _notify(later + timedelta(minutes=7))
    assert len(await _alerts(lead)) == 1

    # Can't for another occurrence is a new alert.
    await _rsvp(alice, meeting_id, later + timedelta(minutes=10), "cant", day="2026-11-19")
    await _notify(later + timedelta(minutes=10) + SETTLED)
    assert [n.payload_json["occurrence_date"] for n in await _alerts(lead)] == [
        "2026-11-12",
        "2026-11-19",
    ]


async def test_two_people_who_cant_make_it_are_two_alerts(lead, alice, bob):
    meeting_id = await _create(lead)
    await _rsvp(alice, meeting_id, T, "cant")
    await _rsvp(bob, meeting_id, T, "cant", reason="Travelling")
    assert (await _notify(T + SETTLED)).rsvp_alerts == 2
    assert sorted(
        (n.subject_user_id, n.payload_json["reason"]) for n in await _alerts(lead)
    ) == sorted([(alice.id, None), (bob.id, "Travelling")])


async def test_the_organizer_answering_for_themselves_is_no_alert(lead, alice):
    meeting_id = await _create(lead)  # a team meeting: the lead is an attendee
    await _rsvp(lead, meeting_id, T, "cant", reason="Clash")
    assert (await _notify(T + SETTLED)).rsvp_alerts == 0
    assert await _alerts(lead) == []


async def test_a_cant_for_an_occurrence_that_has_started_is_no_alert(lead, alice):
    meeting_id = await _create(lead)
    # Answered 30 s before the start; the burst is ready only after the start.
    await _rsvp(alice, meeting_id, S - timedelta(seconds=30), "cant")
    assert (await _notify(S + timedelta(seconds=31))).rsvp_alerts == 0
    assert await _alerts(lead) == []


async def test_a_deactivated_organizer_gets_no_alert(lead, alice):
    meeting_id = await _create(lead)
    await _rsvp(alice, meeting_id, T, "cant")
    await _set(lead, is_active=False)
    assert (await _notify(T + SETTLED)).rsvp_alerts == 0
    assert await _alerts(lead) == []


async def test_a_burst_that_starts_and_ends_at_cant_is_no_change(lead, alice, bob):
    meeting_id = await _create(lead)
    # alice's can't while the organizer was deactivated was never alerted.
    await _set(lead, is_active=False)
    await _rsvp(alice, meeting_id, T, "cant")
    await _notify(T + SETTLED)
    await _set(lead, is_active=True)
    # One burst each: alice cant -> going -> cant (she ends where she began); bob going -> cant
    # -> going (he ends going). Neither is a change into can't.
    later = T + timedelta(minutes=10)
    await _rsvp(alice, meeting_id, later, "going")
    await _rsvp(bob, meeting_id, later, "going")
    await _rsvp(alice, meeting_id, later + timedelta(seconds=10), "cant")
    await _rsvp(bob, meeting_id, later + timedelta(seconds=10), "cant")
    await _rsvp(bob, meeting_id, later + timedelta(seconds=20), "going")
    assert (await _notify(later + timedelta(seconds=20) + SETTLED)).rsvp_alerts == 0
    assert await _alerts(lead) == []


async def test_a_cant_in_the_burst_that_cancels_the_series_is_no_alert(lead, alice):
    meeting_id = await _create(lead)
    await _rsvp(alice, meeting_id, T, "cant")
    await _write(
        lead, T + timedelta(seconds=10), meeting_service.cancel_meeting, meeting_id=meeting_id
    )
    assert (await _notify(T + timedelta(seconds=10) + SETTLED)).rsvp_alerts == 0
    assert await _alerts(lead) == []


async def test_an_organizer_who_can_no_longer_see_the_meeting_gets_no_alert(lead, alice):
    # A selected meeting that does not list its organizer; the organizer is then made a member,
    # so they no longer see it (D-09) and must not read alice's reason.
    meeting_id = await _create(lead, audience="selected", attendee_ids=[alice.id])
    await _rsvp(alice, meeting_id, T, "cant", reason="Private")
    await _set(lead, role="member")
    assert (await _notify(T + SETTLED)).rsvp_alerts == 0
    assert await _alerts(lead) == []
