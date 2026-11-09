"""The meeting calendar over REST (CAL-01..CAL-03; D-08..D-16, D-33..D-35, A20, A22).

Time is pinned with time-machine (ADR 0013) and every login happens inside the travel block,
because a JWT minted at real time is wrong inside it. Berlin is UTC+2 until 2026-10-25 and UTC+1
after it, so a weekly 20:00 Berlin meeting is 18:00Z, then 19:00Z.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
import time_machine
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from src.core.db import SessionLocal
from src.models import ActivityEvent, Meeting, MeetingAttendee, MeetingChange, Notification
from src.services import user_service

OCT_10 = datetime(2026, 10, 10, 9, 0, tzinfo=UTC)

WEEKLY_SYNC = {
    "title": "Weekly sync",
    "kind": "sync",
    "tz": "Europe/Berlin",
    "start_local": "2026-10-15T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
}


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _system_user() -> None:
    async with SessionLocal() as db:
        await user_service.github_system_user(db)
        await db.commit()


async def _count(model) -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def test_tracer_lead_creates_weekly_meeting_member_lists_occurrences(
    client, lead, alice, login
):
    await _system_user()
    with _travel(OCT_10):
        lead_auth = await login(client, lead.username)
        r = await client.post("/api/v1/meetings", json=WEEKLY_SYNC, headers=lead_auth)
        assert r.status_code == 201, r.text
        series = r.json()
        assert series["revision"] == 1
        assert series["title"] == "Weekly sync"
        assert series["tz"] == "Europe/Berlin"
        assert series["start_local"] == "2026-10-15T20:00"
        assert series["recurrence"] == "weekly"
        assert series["audience"] == "team"
        assert series["attendees"] == []
        assert series["organizer"]["id"] == lead.id
        assert [o["start"] for o in series["next_occurrences"][:3]] == [
            "2026-10-15T18:00:00Z",
            "2026-10-22T18:00:00Z",
            "2026-10-29T19:00:00Z",
        ]
        assert len(series["next_occurrences"]) == 10

        alice_auth = await login(client, alice.username)
        r = await client.get(
            "/api/v1/meetings",
            params={"from": "2026-10-14", "to": "2026-11-01"},
            headers=alice_auth,
        )
        assert r.status_code == 200, r.text
        rows = r.json()

    assert [row["start"] for row in rows] == [
        "2026-10-15T18:00:00Z",
        "2026-10-22T18:00:00Z",
        "2026-10-29T19:00:00Z",
    ]
    assert [row["occurrence_date"] for row in rows] == ["2026-10-15", "2026-10-22", "2026-10-29"]
    assert [row["end"] for row in rows] == [
        "2026-10-15T19:00:00Z",
        "2026-10-22T19:00:00Z",
        "2026-10-29T20:00:00Z",
    ]
    for row in rows:
        assert row["meeting_id"] == series["id"]
        assert row["start_local"].endswith("T20:00")
        assert row["tz"] == "Europe/Berlin"
        assert row["status"] == "scheduled"
        assert row["title"] == "Weekly sync"
        assert row["kind"] == "sync"
        assert row["duration_min"] == 60
        assert row["moved_from"] is None
        assert row["my_rsvp"] is None
        assert row["is_attendee"] is True
        # The lead and alice; never the built-in GitHub account.
        assert row["rsvp_counts"] == {"going": 0, "maybe": 0, "cant": 0, "none": 2}

    async with SessionLocal() as db:
        changes = (await db.execute(select(MeetingChange))).scalars().all()
    assert [(c.meeting_id, c.kind, c.actor_id, c.occurrence_date) for c in changes] == [
        (series["id"], "create", lead.id, None)
    ]
    assert changes[0].payload_json["start_local"] == "2026-10-15T20:00"
    assert changes[0].payload_json["tz"] == "Europe/Berlin"
    # A meeting write is not a ticket event and rings no bell (D-34).
    assert await _count(ActivityEvent) == 0
    assert await _count(Notification) == 0


async def test_meeting_changes_is_append_only(client, lead, login):
    with _travel(OCT_10):
        auth = await login(client, lead.username)
        r = await client.post("/api/v1/meetings", json=WEEKLY_SYNC, headers=auth)
        assert r.status_code == 201, r.text
    for statement in ("UPDATE meeting_changes SET kind = 'edit'", "DELETE FROM meeting_changes"):
        async with SessionLocal() as db:
            with pytest.raises(IntegrityError, match="append-only"):
                await db.execute(text(statement))
            await db.rollback()
    assert await _count(MeetingChange) == 1


async def test_series_is_stored_as_the_organizers_wall_time(client, lead, login):
    with _travel(OCT_10):
        auth = await login(client, lead.username)
        r = await client.post("/api/v1/meetings", json=WEEKLY_SYNC, headers=auth)
        assert r.status_code == 201, r.text
    async with SessionLocal() as db:
        meeting = (await db.execute(select(Meeting))).scalar_one()
        attendees = (await db.execute(select(MeetingAttendee))).scalars().all()
    assert (meeting.tz, meeting.start_local, meeting.organizer_id) == (
        "Europe/Berlin",
        "2026-10-15T20:00",
        lead.id,
    )
    assert meeting.updated_by == lead.id
    assert attendees == []
