"""The meeting notices end to end (CAL-05; D-11, D-20, D-21, D-25, D-33, A4, A5, A18, A19): the
worker's minute `meeting_notify` job turns `meeting_changes` into bell notices, once, a minute
after the last change, for the meeting's attendees but never the actor.

Time is pinned with time-machine (ADR 0013) and `now` is passed explicitly. Moscow is UTC+3 all
year: the weekly Thursday 20:00 Moscow sync is 17:00Z, first on Thursday 2026-11-12.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any

import time_machine
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import (
    Meeting,
    MeetingChange,
    MeetingNotice,
    MeetingNotifyCursor,
    Notification,
    ScheduledRun,
    User,
)
from src.services import meeting_notify_service, meeting_service
from src.services.notification_service import (
    MEETING_CANCELLED,
    MEETING_CHANGED,
    MEETING_CREATED,
)
from src.worker import jobs, scheduler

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


# ── Change notices (Task 2): debounce, mapping, recipients, attendees, crash, cursor ─────────


async def _notify(at: datetime) -> int:
    """One run of the notify service at `at`, committed like the job's transaction."""
    async with SessionLocal() as db:
        with _travel(at):
            result = await meeting_notify_service.run(db, now=at)
        await db.commit()
    return result.change_notices


async def _write(lead: User, at: datetime, fn, /, **kwargs: Any):
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        with _travel(at):
            out = await fn(db, actor=actor, now=at, **kwargs)
        await db.commit()
        return out


async def _edit(lead: User, meeting_id: int, at: datetime, **changes: Any) -> None:
    async with SessionLocal() as db:
        revision = (await db.get(Meeting, meeting_id)).revision
    await _write(
        lead,
        at,
        meeting_service.update_meeting,
        meeting_id=meeting_id,
        changes={"revision": revision, **changes},
    )


async def _move(lead: User, meeting_id: int, day: str, start_local: str, at: datetime) -> None:
    await _write(
        lead,
        at,
        meeting_service.set_exception,
        meeting_id=meeting_id,
        date_raw=day,
        action="move",
        start_local=start_local,
    )


async def _skip(lead: User, meeting_id: int, day: str, at: datetime) -> None:
    await _write(
        lead, at, meeting_service.set_exception, meeting_id=meeting_id, date_raw=day, action="skip"
    )


async def _restore(lead: User, meeting_id: int, day: str, at: datetime) -> None:
    await _write(lead, at, meeting_service.clear_exception, meeting_id=meeting_id, date_raw=day)


async def _cancel(lead: User, meeting_id: int, at: datetime) -> None:
    await _write(lead, at, meeting_service.cancel_meeting, meeting_id=meeting_id)


async def _announced(lead: User, at: datetime = MONDAY, **overrides: Any) -> int:
    """A meeting created at `at` whose `meeting_created` notices already went out."""
    meeting_id = await _create(lead, at, **overrides)
    await _notify(at + timedelta(seconds=61))
    return meeting_id


async def _since(after_id: int, *reasons: str) -> list[Notification]:
    return [n for n in await _notices(*reasons) if n.id > after_id]


async def _last_note_id() -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.coalesce(func.max(Notification.id), 0)))).scalar_one()


def _view(notes: list[Notification]) -> list[tuple]:
    return sorted(
        (n.user_id, n.reason, n.payload_json["scope"], n.payload_json["occurrence_date"])
        for n in notes
    )


T1 = MONDAY + timedelta(minutes=10)


async def test_two_quick_edits_make_one_changed_notice_a_minute_after_the_second(lead, alice, bob):
    meeting_id = await _announced(lead)
    mark = await _last_note_id()
    await _edit(lead, meeting_id, T1, start_local="2026-11-12T19:00")
    await _edit(lead, meeting_id, T1 + timedelta(seconds=50), start_local="2026-11-12T18:30")

    # 61 s after the first edit the second one is 11 s old: the meeting is not quiet yet.
    assert await _notify(T1 + timedelta(seconds=61)) == 0
    assert await _notify(T1 + timedelta(seconds=111)) == 2
    notes = await _since(mark)
    assert _view(notes) == [
        (alice.id, MEETING_CHANGED, "series", "2026-11-12"),
        (bob.id, MEETING_CHANGED, "series", "2026-11-12"),
    ]
    assert notes[0].payload_json["start"] == "2026-11-12T15:30:00Z"
    assert notes[0].payload_json["old_start"] == "2026-11-12T17:00:00Z"


async def test_one_meetings_edits_never_hold_back_anothers_notice(lead, alice):
    first = await _announced(lead)
    second = await _announced(lead, title="Retro")
    mark = await _last_note_id()
    await _edit(lead, first, T1, start_local="2026-11-12T19:00")
    await _edit(lead, second, T1 + timedelta(seconds=50), start_local="2026-11-12T21:00")

    assert await _notify(T1 + timedelta(seconds=61)) == 1
    assert [n.meeting_id for n in await _since(mark)] == [first]
    assert await _notify(T1 + timedelta(seconds=111)) == 1
    assert [n.meeting_id for n in await _since(mark)] == [first, second]


async def test_a_series_time_edit_names_the_next_occurrence_under_the_new_rule(lead, alice):
    meeting_id = await _announced(lead)
    mark = await _last_note_id()
    await _edit(lead, meeting_id, T1, start_local="2026-11-13T19:00")
    assert await _notify(T1 + timedelta(seconds=61)) == 1
    (note,) = await _since(mark)
    assert (note.user_id, note.reason) == (alice.id, MEETING_CHANGED)
    assert note.link == f"/meetings?occ={meeting_id}:2026-11-13"
    assert note.payload_json == {
        "scope": "series",
        "occurrence_date": "2026-11-13",
        "start": "2026-11-13T16:00:00Z",
        "old_start": "2026-11-12T17:00:00Z",
        "title": "Thursday sync",
        "recurrence": "weekly",
        "change": "retimed",
    }

    # A later second time edit is a new change: a second notice (a new variant).
    later = T1 + timedelta(minutes=5)
    await _edit(lead, meeting_id, later, tz="Europe/Berlin")
    assert await _notify(later + timedelta(seconds=61)) == 1
    assert [n.payload_json["start"] for n in await _since(mark)] == [
        "2026-11-13T16:00:00Z",
        "2026-11-13T18:00:00Z",
    ]
    # A recurrence edit is a time edit too.
    last = later + timedelta(minutes=5)
    await _edit(lead, meeting_id, last, recurrence="biweekly")
    assert await _notify(last + timedelta(seconds=61)) == 1


async def test_cosmetic_edits_notes_and_rsvps_notify_nobody(lead, alice):
    meeting_id = await _announced(lead)
    mark = await _last_note_id()
    await _edit(lead, meeting_id, T1, title="Weekly sync")
    await _edit(lead, meeting_id, T1, agenda_md="1. Demo")
    await _edit(lead, meeting_id, T1, call_url="https://meet.example.com/sync")
    await _edit(lead, meeting_id, T1, duration_min=45)
    await _edit(lead, meeting_id, T1, until_date="2026-12-31")
    await _write(
        alice,
        T1,
        meeting_service.set_rsvp,
        meeting_id=meeting_id,
        date_raw="2026-11-12",
        response="cant",
    )
    async with SessionLocal() as db:
        db.add(
            MeetingChange(
                meeting_id=meeting_id,
                actor_id=lead.id,
                kind="notes",
                occurrence_date=NOV_12,
                payload_json={"doc_path": "meetings/2026-11-12-sync", "created": True},
                created_at=T1,
            )
        )
        await db.commit()

    assert await _notify(T1 + timedelta(seconds=61)) == 0
    assert await _since(mark) == []
    async with SessionLocal() as db:
        cursor = await db.get(MeetingNotifyCursor, meeting_id)
        last = (await db.execute(select(func.max(MeetingChange.id)))).scalar_one()
    assert cursor.last_change_id == last  # the burst is done, just silent


async def test_a_move_names_both_starts_and_a_later_move_back_is_a_new_notice(lead, alice):
    meeting_id = await _announced(lead)
    mark = await _last_note_id()
    await _move(lead, meeting_id, "2026-11-12", "2026-11-13T20:00", T1)
    assert await _notify(T1 + timedelta(seconds=61)) == 1
    (note,) = await _since(mark)
    assert (note.reason, note.link) == (MEETING_CHANGED, f"/meetings?occ={meeting_id}:2026-11-12")
    assert note.payload_json == {
        "scope": "occurrence",
        "occurrence_date": "2026-11-12",
        "start": "2026-11-13T17:00:00Z",
        "old_start": "2026-11-12T17:00:00Z",
        "title": "Thursday sync",
        "recurrence": "weekly",
        "change": "moved",
    }

    # Back to the first time in a later burst (A4: the variant is the later change's id).
    later = T1 + timedelta(minutes=5)
    await _move(lead, meeting_id, "2026-11-12", "2026-11-12T20:00", later)
    assert await _notify(later + timedelta(seconds=61)) == 1
    back = (await _since(mark))[-1]
    assert (back.reason, back.payload_json["scope"]) == (MEETING_CHANGED, "occurrence")
    assert back.payload_json["start"] == "2026-11-12T17:00:00Z"
    assert back.payload_json["old_start"] == "2026-11-13T17:00:00Z"


async def test_a_skip_cancels_the_occurrence_and_a_restore_changes_it_back(lead, alice):
    meeting_id = await _announced(lead)
    mark = await _last_note_id()
    await _skip(lead, meeting_id, "2026-11-19", T1)
    assert await _notify(T1 + timedelta(seconds=61)) == 1
    (skip,) = await _since(mark)
    assert (skip.reason, skip.payload_json["scope"], skip.payload_json["occurrence_date"]) == (
        MEETING_CANCELLED,
        "occurrence",
        "2026-11-19",
    )

    later = T1 + timedelta(minutes=5)
    await _restore(lead, meeting_id, "2026-11-19", later)
    assert await _notify(later + timedelta(seconds=61)) == 1
    restore = (await _since(mark))[-1]
    assert (restore.reason, restore.payload_json["scope"]) == (MEETING_CHANGED, "occurrence")
    assert restore.payload_json["start"] == "2026-11-19T17:00:00Z"
    # R1 WR-05: back on after a skip, not moved from anywhere.
    assert (restore.payload_json["old_start"], restore.payload_json["change"]) == (None, "back_on")


async def test_a_move_of_a_skipped_occurrence_is_back_on_not_moved_from_the_cancelled_slot(
    lead, alice
):
    """R1 WR-05: people were told 19 Nov was cancelled; a move of that skipped occurrence to
    20 Nov reads as "back on" at the new time, never "moved from Thu 19 Nov"."""
    meeting_id = await _announced(lead)
    await _skip(lead, meeting_id, "2026-11-19", T1)
    await _notify(T1 + timedelta(seconds=61))
    mark = await _last_note_id()
    later = T1 + timedelta(minutes=5)
    await _move(lead, meeting_id, "2026-11-19", "2026-11-20T20:00", later)
    assert await _notify(later + timedelta(seconds=61)) == 1
    (note,) = await _since(mark)
    assert note.reason == MEETING_CHANGED
    assert note.payload_json["start"] == "2026-11-20T17:00:00Z"
    assert (note.payload_json["old_start"], note.payload_json["change"]) == (None, "back_on")

    # A later move of the now-moved occurrence is a plain move again.
    last = later + timedelta(minutes=5)
    await _move(lead, meeting_id, "2026-11-19", "2026-11-21T20:00", last)
    assert await _notify(last + timedelta(seconds=61)) == 1
    moved = (await _since(mark))[-1]
    assert moved.payload_json["old_start"] == "2026-11-20T17:00:00Z"
    assert moved.payload_json["change"] == "moved"


async def test_a_restore_on_a_cancelled_series_announces_nothing(lead, alice):
    """R1 CR-01: a restore is allowed on a cancelled series (D-35), but its occurrence is not
    happening, so neither a restored skip nor a restored move reads as "back on" or "moved"."""
    meeting_id = await _announced(lead)
    await _skip(lead, meeting_id, "2026-11-19", T1)
    await _move(lead, meeting_id, "2026-11-26", "2026-11-27T20:00", T1)
    await _notify(T1 + timedelta(seconds=61))
    later = T1 + timedelta(minutes=5)
    await _cancel(lead, meeting_id, later)
    await _notify(later + timedelta(seconds=61))
    mark = await _last_note_id()

    again = later + timedelta(minutes=5)
    await _restore(lead, meeting_id, "2026-11-19", again)
    await _restore(lead, meeting_id, "2026-11-26", again)
    assert await _notify(again + timedelta(seconds=61)) == 0
    assert await _since(mark) == []
    async with SessionLocal() as db:  # the burst is consumed, not left for a later minute
        cursor = await db.get(MeetingNotifyCursor, meeting_id)
        last = (
            await db.execute(
                select(func.max(MeetingChange.id)).where(MeetingChange.meeting_id == meeting_id)
            )
        ).scalar_one()
    assert cursor.last_change_id == last


async def test_series_notices_during_a_call_name_the_next_occurrence_not_the_one_on(
    lead, alice, bob
):
    """R1 WR-01: a series cancel, time edit or removal made during the 17:00-18:00Z call names
    the next week's occurrence, whose start is ahead, so its Telegram DM (expiring at the start)
    is still queued; the call in progress is never the anchor."""
    from src.services import telegram_outbox_service as tos

    during = datetime(2026, 11, 12, 17, 10, tzinfo=UTC)
    run_at = during + timedelta(seconds=61)

    retimed = await _announced(lead, audience="selected", attendee_ids=[alice.id, bob.id])
    cancelled = await _announced(lead)
    mark = await _last_note_id()
    # 19:00 Moscow today has passed too, so the new rule's next call is next week's.
    await _edit(lead, retimed, during, start_local="2026-11-12T19:00", attendee_ids=[alice.id])
    await _cancel(lead, cancelled, during)
    await _notify(run_at)
    notes = await _since(mark)
    assert sorted(
        (n.meeting_id, n.user_id, n.reason, n.payload_json["scope"]) for n in notes
    ) == sorted(
        [
            (retimed, alice.id, MEETING_CHANGED, "series"),
            (retimed, bob.id, MEETING_CANCELLED, "removed"),
            (cancelled, alice.id, MEETING_CANCELLED, "series"),
            (cancelled, bob.id, MEETING_CANCELLED, "series"),
        ]
    )
    for n in notes:
        assert n.payload_json["occurrence_date"] == "2026-11-19"
        assert n.link.endswith(":2026-11-19")
        assert tos.meeting_start(n) > run_at  # the DM is queued, not dropped as expired
    (removal,) = [n for n in notes if n.payload_json["scope"] == "removed"]
    assert removal.payload_json["lost_dates"] == ["2026-11-19", "2026-11-26"]  # not the 12th
    (retime,) = [n for n in notes if n.reason == MEETING_CHANGED]
    assert retime.payload_json["start"] == "2026-11-19T16:00:00Z"
    assert retime.payload_json["old_start"] == "2026-11-19T17:00:00Z"


async def test_a_cancel_wins_its_burst_and_is_the_only_notice(lead, alice, bob):
    meeting_id = await _announced(lead)
    mark = await _last_note_id()
    await _move(lead, meeting_id, "2026-11-12", "2026-11-13T20:00", T1)
    await _cancel(lead, meeting_id, T1 + timedelta(seconds=20))
    assert await _notify(T1 + timedelta(seconds=81)) == 2
    notes = await _since(mark)
    assert _view(notes) == [
        (alice.id, MEETING_CANCELLED, "series", "2026-11-12"),
        (bob.id, MEETING_CANCELLED, "series", "2026-11-12"),
    ]


async def test_a_create_and_its_edits_in_one_burst_are_one_created_notice(lead, alice):
    meeting_id = await _create(lead, MONDAY)
    await _edit(lead, meeting_id, MONDAY + timedelta(seconds=20), start_local="2026-11-12T19:00")
    await _move(lead, meeting_id, "2026-11-12", "2026-11-12T21:00", MONDAY + timedelta(seconds=30))
    assert await _notify(MONDAY + timedelta(seconds=91)) == 1
    (note,) = await _notices()
    assert (note.user_id, note.reason) == (alice.id, MEETING_CREATED)
    assert note.payload_json["start"] == "2026-11-12T18:00:00Z"  # the final state


async def test_the_actor_is_never_notified_but_another_lead_is(lead, mk_user, alice):
    second = await mk_user("lead2", "Lead Two", role="lead")
    meeting_id = await _announced(lead)
    mark = await _last_note_id()
    await _move(lead, meeting_id, "2026-11-12", "2026-11-13T20:00", T1)
    assert await _notify(T1 + timedelta(seconds=61)) == 2
    assert sorted(n.user_id for n in await _since(mark)) == sorted([alice.id, second.id])

    # The second lead's own change reaches the first lead, not the second.
    later = T1 + timedelta(minutes=5)
    await _skip(second, meeting_id, "2026-11-19", later)
    assert await _notify(later + timedelta(seconds=61)) == 2
    skips = await _since(mark, MEETING_CANCELLED)
    assert sorted(n.user_id for n in skips) == sorted([alice.id, lead.id])


async def test_a_change_to_an_occurrence_that_is_over_is_dropped(lead, alice):
    meeting_id = await _announced(lead)
    mark = await _last_note_id()
    # Thursday 19:00 Moscow: the 20:00 call moves to 19:30 and ends at 20:30 Moscow (17:30Z).
    at = datetime(2026, 11, 12, 16, 0, tzinfo=UTC)
    await _move(lead, meeting_id, "2026-11-12", "2026-11-12T19:30", at)
    # The worker was down until after the call ended.
    assert await _notify(datetime(2026, 11, 12, 17, 31, tzinfo=UTC)) == 0
    assert await _since(mark) == []


async def test_a_cancel_of_a_series_with_nothing_upcoming_is_dropped(lead, alice):
    meeting_id = await _announced(lead, recurrence="once")
    mark = await _last_note_id()
    await _cancel(lead, meeting_id, datetime(2026, 11, 12, 17, 10, tzinfo=UTC))  # in progress
    assert await _notify(datetime(2026, 11, 12, 18, 1, tzinfo=UTC)) == 0
    assert await _since(mark) == []


async def test_a_newly_invited_person_gets_one_created_notice(lead, alice, bob, carol):
    meeting_id = await _announced(lead, audience="selected", attendee_ids=[alice.id, bob.id])
    mark = await _last_note_id()
    await _edit(lead, meeting_id, T1, attendee_ids=[alice.id, bob.id, carol.id])
    assert await _notify(T1 + timedelta(seconds=61)) == 1
    (note,) = await _since(mark)
    assert (note.user_id, note.reason, note.payload_json["scope"]) == (
        carol.id,
        MEETING_CREATED,
        "series",
    )


async def test_a_switch_from_selected_to_team_announces_only_the_newcomers(lead, alice, bob, carol):
    """From the R1 api-notify probe: widening a `selected` meeting to the team tells only the
    people who were not invited before; the listed ones hear nothing new."""
    meeting_id = await _announced(lead, audience="selected", attendee_ids=[alice.id, bob.id])
    mark = await _last_note_id()
    await _edit(lead, meeting_id, T1, audience="team")
    await _notify(T1 + timedelta(seconds=61))
    notes = await _since(mark)
    assert [(n.user_id, n.reason) for n in notes] == [(carol.id, MEETING_CREATED)]


async def test_a_removed_person_gets_one_cancelled_notice_listing_the_lost_dates(lead, alice, bob):
    meeting_id = await _announced(lead, audience="selected", attendee_ids=[alice.id, bob.id])
    mark = await _last_note_id()
    await _edit(lead, meeting_id, T1, attendee_ids=[alice.id])
    assert await _notify(T1 + timedelta(seconds=61)) == 1
    (note,) = await _since(mark)
    assert (note.user_id, note.reason, note.link) == (
        bob.id,
        MEETING_CANCELLED,
        f"/meetings?occ={meeting_id}:2026-11-12",
    )
    # The next 14 days from Monday 9 November: the 12th and the 19th, not the 26th.
    assert note.payload_json["scope"] == "removed"
    assert note.payload_json["lost_dates"] == ["2026-11-12", "2026-11-19"]


async def test_a_person_removed_from_a_meeting_three_weeks_away_hears_nothing(lead, alice, bob):
    meeting_id = await _announced(
        lead,
        audience="selected",
        attendee_ids=[alice.id, bob.id],
        start_local="2026-11-29T20:00",
        recurrence="once",
    )
    mark = await _last_note_id()
    await _edit(lead, meeting_id, T1, attendee_ids=[alice.id])
    assert await _notify(T1 + timedelta(seconds=61)) == 0
    assert await _since(mark) == []


async def test_a_crash_after_the_ledger_rolls_everything_back_and_the_next_minute_sends_once(
    lead, alice, bob, monkeypatch
):
    meeting_id = await _create(lead, MONDAY)

    async def boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("crash after the ledger insert")

    monkeypatch.setattr(meeting_notify_service.notification_service, "notify_user", boom)
    outcomes = await _run(MONDAY + timedelta(seconds=61))
    # R1 WR-03: the meeting's savepoint rolls its burst back. R3 WR-03: one failing meeting
    # alone never fails the run (it is logged), so the minute is `done` with nothing written.
    assert [o.status for o in outcomes] == ["done"]
    assert await _count(MeetingNotice) == 0
    assert await _notices() == []
    async with SessionLocal() as db:
        assert await db.get(MeetingNotifyCursor, meeting_id) is None

    monkeypatch.undo()
    assert [o.status for o in await _run(MONDAY + timedelta(seconds=121))] == ["done"]
    assert sorted(n.user_id for n in await _notices()) == sorted([alice.id, bob.id])
    assert await _count(MeetingNotice) == 2


async def test_two_meetings_failing_with_nothing_else_fail_the_run(lead, alice, monkeypatch):
    """R2 WR-03, R3 WR-03: a systemic fault (here `notify_user` raising for every meeting)
    fails the minute once the failures span two meetings and nothing succeeded."""
    await _create(lead, MONDAY)
    await _create(lead, MONDAY, start_local="2026-11-13T20:00")

    async def boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("crash after the ledger insert")

    monkeypatch.setattr(meeting_notify_service.notification_service, "notify_user", boom)
    outcomes = await _run(MONDAY + timedelta(seconds=61))
    assert [o.status for o in outcomes] == ["failed"]
    assert outcomes[0].error == (
        "MeetingNotifyError: meeting_notify: all 2 unit(s) of 2 meetings failed, first RuntimeError"
    )
    async with SessionLocal() as db:
        (run,) = (
            await db.execute(select(ScheduledRun).where(ScheduledRun.job == "meeting_notify"))
        ).scalars()
        assert (run.status, run.attempts) == ("failed", 1)
    assert await _count(MeetingNotice) == 0


async def test_a_failing_statement_never_puts_a_title_in_the_log(lead, alice, caplog, monkeypatch):
    """R3 WR-02: a SQLAlchemy error's text carries `[parameters: …]` (here a notice payload with
    the meeting title). The skip line names the class and the driver class, its traceback is
    frames only, and the failed run's scheduler line has no chained cause: "Secret" appears in
    no record of any logger, at any level."""
    from sqlalchemy.exc import IntegrityError

    await _create(lead, MONDAY, title="Secret retro")
    await _create(lead, MONDAY, title="Secret planning", start_local="2026-11-13T20:00")

    async def leak(*_args: Any, **_kwargs: Any) -> None:
        raise IntegrityError(
            "INSERT INTO notifications (payload_json) VALUES (?)",
            {"payload_json": '{"title": "Secret retro"}'},
            Exception("Secret driver text"),
        )

    monkeypatch.setattr(meeting_notify_service.notification_service, "notify_user", leak)
    caplog.set_level(logging.DEBUG, logger="tracker")
    outcomes = await _run(MONDAY + timedelta(seconds=61))
    assert [o.status for o in outcomes] == ["failed"]
    assert "Secret" not in (outcomes[0].error or "")
    skips = [r for r in caplog.records if r.getMessage().startswith("meeting_notify: meeting ")]
    assert [r.getMessage().split("\n")[0].split(": ", 1)[1] for r in skips] == [
        "meeting 1 skipped (changes): IntegrityError (Exception)",
        "meeting 2 skipped (changes): IntegrityError (Exception)",
    ]
    assert "Traceback (frames only):" in skips[0].getMessage()
    assert [r for r in caplog.records if "job meeting_notify failed" in r.getMessage()]
    assert all(r.exc_info is None for r in skips)
    assert "Secret" not in caplog.text
    for record in caplog.records:
        assert "Secret" not in record.getMessage()
        if record.exc_info:
            assert "Secret" not in "".join(logging.Formatter().formatException(record.exc_info))


async def test_one_poison_meeting_alone_keeps_the_minute_done(lead, alice, caplog):
    """R3 WR-03: a meeting whose zone the tzdata dropped, with no other meeting due, is logged
    once (a warning, by class) and the minute stays `done`, with nothing at ERROR."""
    bad = await _create(lead, MONDAY)
    await _poison_zone(bad)
    caplog.set_level(logging.DEBUG, logger="tracker")
    for minutes in (1, 2, 3):
        outcomes = await _run(MONDAY + timedelta(minutes=minutes, seconds=1))
        assert [o.status for o in outcomes] == ["done"]
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    lines = [r for r in caplog.records if r.getMessage().startswith("meeting_notify: meeting ")]
    assert [r.getMessage().split("\n")[0] for r in lines] == [
        f"meeting_notify: meeting {bad} skipped (changes): ZoneInfoNotFoundError",
        f"meeting_notify: meeting {bad} skipped (reminders): ZoneInfoNotFoundError",
    ]
    assert [r.levelno for r in lines] == [logging.WARNING] * 2


async def _poison_zone(meeting_id: int) -> None:
    """A stored zone the tzdata no longer has (a rename in a tzdata update): every expansion of
    the meeting raises."""
    from sqlalchemy import update

    async with SessionLocal() as db:
        await db.execute(update(Meeting).where(Meeting.id == meeting_id).values(tz="Gone/Zone"))
        await db.commit()


async def test_one_failing_meeting_is_skipped_and_never_stops_the_others(lead, alice, caplog):
    """R1 WR-03: a meeting whose burst or reminders raise is logged by id and exception class
    (no traceback) and skipped with its cursor where it was; every other meeting's change
    notices and reminders still go out in the same minute."""
    # A hand-repaired change row with no `from_start` (KeyError in the burst) on this one.
    torn = await _announced(lead, MONDAY, start_local="2026-11-10T21:00", recurrence="once")
    later = MONDAY + timedelta(minutes=5)
    bad = await _create(lead, later)
    good = await _create(lead, later, start_local="2026-11-10T20:00", recurrence="once")
    async with SessionLocal() as db:
        db.add(
            MeetingChange(
                meeting_id=torn,
                actor_id=lead.id,
                kind="move",
                occurrence_date=date(2026, 11, 10),
                payload_json={},
                created_at=later,
            )
        )
        await db.commit()
    await _poison_zone(bad)

    # Monday 21:00:30 Moscow: inside the 24 h lead of Tuesday's 20:00 and 21:00 calls.
    at = datetime(2026, 11, 9, 18, 0, 30, tzinfo=UTC)
    caplog.set_level(logging.WARNING, logger="tracker.worker")
    result_outcomes = await _run(at)
    assert [o.status for o in result_outcomes] == ["done"]

    created = [n for n in await _notices(MEETING_CREATED) if n.meeting_id == good]
    assert [n.user_id for n in created] == [alice.id]
    async with SessionLocal() as db:
        reminders = (
            await db.execute(
                select(Notification.meeting_id, Notification.user_id).where(
                    Notification.reason == "meeting_reminder"
                )
            )
        ).all()
        assert sorted(reminders) == sorted(
            (m, u) for m in (good, torn) for u in (lead.id, alice.id)
        )
        assert await db.get(MeetingNotifyCursor, bad) is None
        torn_cursor = await db.get(MeetingNotifyCursor, torn)
        last_torn = (
            await db.execute(
                select(func.max(MeetingChange.id)).where(MeetingChange.meeting_id == torn)
            )
        ).scalar_one()
    assert torn_cursor.last_change_id < last_torn  # not moved past the failing burst

    lines = [r for r in caplog.records if "meeting_notify: meeting" in r.getMessage()]
    assert {r.getMessage().split("\n")[0] for r in lines} == {
        f"meeting_notify: meeting {bad} skipped (changes): ZoneInfoNotFoundError",
        f"meeting_notify: meeting {bad} skipped (reminders): ZoneInfoNotFoundError",
        f"meeting_notify: meeting {torn} skipped (changes): KeyError",
    }
    # R2 WR-03: the run's first line carries the traceback, the others only the class. R3
    # WR-02: as frames in the message, never `exc_info` (whose text could carry user text).
    assert lines[0].getMessage().split("\n")[1] == "Traceback (frames only):"
    assert all("\n" not in r.getMessage() for r in lines[1:])
    assert all(r.exc_info is None for r in lines)


async def test_a_meeting_that_keeps_failing_is_logged_once_an_hour(lead, alice, caplog):
    """R2 WR-03: a poison burst keeps its cursor and fails again every minute; its warning is
    written at most once an hour (in-process), and the minute stays `done` while another
    meeting's work goes through."""
    bad = await _create(lead, MONDAY)
    await _poison_zone(bad)
    # Tuesday 11:00 Moscow, inside the 24 h lead all along: its reminders are a unit that works.
    good = await _create(lead, MONDAY, start_local="2026-11-10T11:00", recurrence="once")
    caplog.set_level(logging.WARNING, logger="tracker.worker")

    def lines() -> list[str]:
        return [
            r.getMessage()
            for r in caplog.records
            if r.getMessage().startswith(f"meeting_notify: meeting {bad} ")
        ]

    first = MONDAY + timedelta(seconds=61)
    assert [o.status for o in await _run(first)] == ["done"]
    assert [line.split("\n")[0] for line in lines()] == [
        f"meeting_notify: meeting {bad} skipped (changes): ZoneInfoNotFoundError",
        f"meeting_notify: meeting {bad} skipped (reminders): ZoneInfoNotFoundError",
    ]
    assert [n.meeting_id for n in await _notices(MEETING_CREATED)] == [good]
    for minutes in (1, 2, 59):
        assert [o.status for o in await _run(first + timedelta(minutes=minutes))] == ["done"]
    assert len(lines()) == 2  # still failing, not logged again within the hour
    await _run(first + timedelta(minutes=60))
    assert len(lines()) == 4


async def test_a_meeting_that_recovers_is_logged_again_at_its_next_failure(lead, alice, caplog):
    """R3 IN-03: the hourly throttle is forgotten once the meeting works again, so a new failure
    within the hour is logged (and not lost)."""
    from sqlalchemy import update

    bad = await _create(lead, MONDAY)
    await _poison_zone(bad)
    caplog.set_level(logging.WARNING, logger="tracker.worker")

    def lines() -> list[str]:
        return [
            r.getMessage().split("\n")[0]
            for r in caplog.records
            if r.getMessage().startswith(f"meeting_notify: meeting {bad} ")
        ]

    first = MONDAY + timedelta(seconds=61)
    await _run(first)
    assert len(lines()) == 2
    async with SessionLocal() as db:  # fixed: the zone is known again
        await db.execute(update(Meeting).where(Meeting.id == bad).values(tz="Europe/Moscow"))
        await db.commit()
    await _run(first + timedelta(minutes=1))
    assert len(lines()) == 2
    await _poison_zone(bad)  # broken again, with a waiting change row
    async with SessionLocal() as db:
        db.add(
            MeetingChange(
                meeting_id=bad,
                actor_id=lead.id,
                kind="move",
                occurrence_date=NOV_12,
                payload_json={},
                created_at=first + timedelta(minutes=1),
            )
        )
        await db.commit()
    await _run(first + timedelta(minutes=3))
    assert (
        lines()
        == [
            f"meeting_notify: meeting {bad} skipped (changes): ZoneInfoNotFoundError",
            f"meeting_notify: meeting {bad} skipped (reminders): ZoneInfoNotFoundError",
        ]
        * 2
    )


async def test_the_cursor_moves_only_past_a_ready_burst_and_changes_stay_untouched(lead, alice):
    meeting_id = await _create(lead, MONDAY)
    async with SessionLocal() as db:
        before = [
            (c.id, c.kind, c.payload_json, c.created_at)
            for c in (await db.execute(select(MeetingChange).order_by(MeetingChange.id))).scalars()
        ]

    assert await _notify(MONDAY + timedelta(seconds=30)) == 0
    async with SessionLocal() as db:
        assert await db.get(MeetingNotifyCursor, meeting_id) is None
    assert await _notify(MONDAY + timedelta(seconds=61)) == 1
    async with SessionLocal() as db:
        cursor = await db.get(MeetingNotifyCursor, meeting_id)
        assert cursor.last_change_id == before[-1][0]
        after = [
            (c.id, c.kind, c.payload_json, c.created_at)
            for c in (await db.execute(select(MeetingChange).order_by(MeetingChange.id))).scalars()
        ]
    assert after == before


async def test_a_time_edit_undone_within_the_burst_notifies_nobody(lead, alice):
    meeting_id = await _announced(lead)
    mark = await _last_note_id()
    await _edit(lead, meeting_id, T1, start_local="2026-11-12T19:00", duration_min=45)
    await _edit(lead, meeting_id, T1 + timedelta(seconds=20), start_local="2026-11-12T20:00")
    assert await _notify(T1 + timedelta(seconds=81)) == 0
    assert await _since(mark) == []


async def test_someone_invited_in_a_burst_that_also_moves_the_series_hears_only_created(
    lead, alice, carol
):
    meeting_id = await _announced(lead, audience="selected", attendee_ids=[alice.id])
    mark = await _last_note_id()
    await _edit(
        lead,
        meeting_id,
        T1,
        attendee_ids=[alice.id, carol.id],
        start_local="2026-11-12T19:00",
    )
    assert await _notify(T1 + timedelta(seconds=61)) == 2
    assert sorted((n.user_id, n.reason) for n in await _since(mark)) == sorted(
        [(alice.id, MEETING_CHANGED), (carol.id, MEETING_CREATED)]
    )


async def test_a_meeting_created_and_cancelled_within_the_debounce_is_never_announced(lead, alice):
    meeting_id = await _create(lead, MONDAY)
    await _cancel(lead, meeting_id, MONDAY + timedelta(seconds=30))
    assert await _notify(MONDAY + timedelta(seconds=91)) == 0
    assert await _notices() == []


# ── The job itself (Task 3): switch, jobs view, quiet log, stale period, idle, prune ─────────


async def test_the_jobs_view_lists_the_job_and_its_switch_turns_it_off(
    client, lead_auth, monkeypatch
):
    jobs = (await client.get("/api/v1/system/jobs", headers=lead_auth)).json()
    assert [j["job"] for j in jobs] == [
        "friday_drafts",
        "daily_reminder",
        "meeting_notify",
        "prune",
        "github_reconcile",
        "github_delivery_sweep",
        "docs_sync",
        "db_schema_refresh",  # Phase 11, a network job
        "pr_digest",  # Phase 12, hourly, listed last
    ]
    row = next(j for j in jobs if j["job"] == "meeting_notify")
    assert (row["enabled"], row["off_reason"]) == (True, None)

    monkeypatch.setattr(settings, "MEETING_NOTIFY_ENABLED", False)
    jobs = (await client.get("/api/v1/system/jobs", headers=lead_auth)).json()
    row = next(j for j in jobs if j["job"] == "meeting_notify")
    assert (row["enabled"], row["off_reason"]) == (False, "turned_off")
    assert await _run(MONDAY) == []
    async with SessionLocal() as db:
        runs = await db.execute(select(func.count()).where(ScheduledRun.job == "meeting_notify"))
        assert runs.scalar_one() == 0


async def test_a_done_run_logs_at_debug_and_a_failing_one_at_error(lead, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG, logger="tracker.worker")
    await _run(MONDAY)
    done = [
        r
        for r in caplog.records
        if r.getMessage().startswith("job ") and " done " in r.getMessage()
    ]
    levels = {r.getMessage().split()[1]: r.levelno for r in done}
    assert levels["meeting_notify"] == logging.DEBUG
    assert levels["prune"] == logging.INFO
    assert levels["friday_drafts" if "friday_drafts" in levels else "docs_sync"] == logging.INFO

    async def boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("broken")

    caplog.clear()
    monkeypatch.setattr(scheduler.jobs, "meeting_notify", boom)
    await _run(MONDAY + timedelta(minutes=1))
    failed = [r for r in caplog.records if "job meeting_notify failed" in r.getMessage()]
    assert [r.levelno for r in failed] == [logging.ERROR]


async def test_a_stale_minute_does_nothing(lead, alice):
    meeting_id = await _create(lead, MONDAY)
    now = MONDAY + timedelta(minutes=5)
    async with SessionLocal() as db:
        with _travel(now):
            await scheduler._run_meeting_notify(
                db, period_key=scheduler.minute_key(now - timedelta(minutes=1)), now=now
            )
        await db.commit()
    assert await _notices() == []
    async with SessionLocal() as db:
        assert await db.get(MeetingNotifyCursor, meeting_id) is None
    assert scheduler.minute_key(datetime(2026, 11, 12, 16, 45, 59, tzinfo=UTC)) == (
        "2026-11-12T16:45Z"
    )


async def test_an_idle_run_writes_only_its_claim(lead):
    assert [o.status for o in await _run(MONDAY + timedelta(minutes=7, seconds=12))] == ["done"]
    async with SessionLocal() as db:
        runs = await db.execute(
            select(ScheduledRun.period_key).where(ScheduledRun.job == "meeting_notify")
        )
        assert list(runs.scalars()) == ["2026-11-09T09:07Z"]
    assert await _count(MeetingNotifyCursor) == 0
    assert await _count(MeetingNotice) == 0
    assert await _count(Notification) == 0


async def test_prune_drops_old_minute_runs_and_old_ledger_rows_only(lead, alice):
    meeting_id = await _create(lead, MONDAY - timedelta(days=40))
    now = MONDAY

    async with SessionLocal() as db:
        for job, age in (
            ("meeting_notify", timedelta(days=3)),
            ("meeting_notify", timedelta(days=1)),
            ("daily_reminder", timedelta(days=3)),
            ("friday_drafts", timedelta(days=170)),
            ("friday_drafts", timedelta(days=190)),
        ):
            at = now - age
            db.add(
                ScheduledRun(
                    job=job,
                    period_key=f"{job}-{age.days}",
                    status="done",
                    attempts=1,
                    started_at=at,
                    finished_at=at,
                )
            )
        long_ago = (now - timedelta(days=31)).date()
        for variant, age, day in (
            ("old", timedelta(days=31), long_ago),
            ("new", timedelta(days=29), long_ago),
            # R1 IN-02: an old row for an occurrence still ahead (a can't alert) is kept.
            ("ahead", timedelta(days=31), NOV_12),
        ):
            db.add(
                MeetingNotice(
                    user_id=alice.id,
                    meeting_id=meeting_id,
                    occurrence_date=day,
                    kind=MEETING_CREATED,
                    variant=variant,
                    created_at=now - age,
                )
            )
        await db.commit()

    async with SessionLocal() as db:
        await jobs.prune(db, now=now)
        await db.commit()

    async with SessionLocal() as db:
        runs = await db.execute(select(ScheduledRun.period_key).order_by(ScheduledRun.period_key))
        assert list(runs.scalars()) == [
            "daily_reminder-3",
            "friday_drafts-170",
            "meeting_notify-1",
        ]
        variants = await db.execute(select(MeetingNotice.variant))
        assert sorted(variants.scalars()) == ["ahead", "new"]


def test_a_series_notice_names_the_next_call_however_many_are_in_progress():
    """R2 IN-06: moves can stack overlapping occurrences (the collision check refuses only an
    identical start, a call lasts up to 8 hours). With five in progress the series' notices
    still name the first occurrence not started, so a cancel is never announced to nobody."""
    from src.core import recurrence

    rule = recurrence.SeriesRule(
        start_local=datetime(2026, 11, 12, 20, 0),
        tz="Europe/Moscow",
        duration_min=480,
        recurrence="weekly",
    )
    stacked = [
        recurrence.ExceptionRule(
            occurrence_date=NOV_12 + timedelta(weeks=i),
            action="move",
            start_local=datetime(2026, 12, 1, 10, 0) + timedelta(minutes=30 * i),
        )
        for i in range(5)
    ]
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    nxt = meeting_notify_service._next_occurrence(rule, stacked, now)
    assert nxt is not None
    assert (nxt.occurrence_date, nxt.start) == (
        date(2026, 12, 17),
        datetime(2026, 12, 17, 17, 0, tzinfo=UTC),
    )
