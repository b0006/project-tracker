"""The meeting calendar over REST (CAL-01..CAL-03; D-08..D-16, D-33..D-35, A20, A22).

Time is pinned with time-machine (ADR 0013) and every login happens inside the travel block,
because a JWT minted at real time is wrong inside it. Berlin is UTC+2 until 2026-10-25 and UTC+1
after it, so a weekly 20:00 Berlin meeting is 18:00Z, then 19:00Z.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
import time_machine
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError

from src.core.db import SessionLocal
from src.models import (
    ActivityEvent,
    DocPage,
    Meeting,
    MeetingAttendee,
    MeetingChange,
    Notification,
    User,
)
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


# ── Create: only a lead, and every invalid field has its own code (D-08, D-10, D-35) ────────


def _body(**changes) -> dict:
    body = dict(WEEKLY_SYNC)
    for key, value in changes.items():
        if value is _DROP:
            body.pop(key, None)
        else:
            body[key] = value
    return body


_DROP = object()


async def _nothing_written() -> None:
    assert await _count(Meeting) == 0
    assert await _count(MeetingAttendee) == 0
    assert await _count(MeetingChange) == 0


@pytest.mark.parametrize(
    "body",
    [WEEKLY_SYNC, {"title": "", "duration_min": 1}],
    ids=["valid", "invalid"],
)
async def test_a_member_never_creates_a_meeting(client, alice, login, body):
    with _travel(OCT_10):
        auth = await login(client, alice.username)
        r = await client.post("/api/v1/meetings", json=body, headers=auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    await _nothing_written()


async def _create(client, auth, body):
    with _travel(OCT_10):
        return await client.post("/api/v1/meetings", json=body, headers=auth)


@pytest.mark.parametrize(
    ("changes", "code", "extra"),
    [
        ({"title": "   "}, "invalid_meeting_title", {}),
        ({"title": _DROP}, "invalid_meeting_title", {}),
        ({"title": "x" * 121}, "invalid_meeting_title", {}),
        ({"kind": "party"}, "invalid_meeting_kind", {}),
        ({"kind": _DROP}, "invalid_meeting_kind", {}),
        ({"tz": "UTC+3"}, "invalid_timezone", {"field": "timezone"}),
        ({"tz": "europe/berlin"}, "invalid_timezone", {"field": "timezone"}),
        ({"start_local": "2026-11-12 20:00"}, "invalid_input", {"field": "start_local"}),
        ({"start_local": "2026-02-30T20:00"}, "invalid_input", {"field": "start_local"}),
        ({"start_local": "1999-12-31T20:00"}, "invalid_input", {"field": "start_local"}),
        ({"start_local": _DROP}, "invalid_input", {"field": "start_local"}),
        ({"duration_min": 4}, "invalid_meeting_duration", {}),
        ({"duration_min": 481}, "invalid_meeting_duration", {}),
        ({"duration_min": True}, "invalid_meeting_duration", {}),
        ({"duration_min": _DROP}, "invalid_meeting_duration", {}),
        ({"recurrence": "monthly"}, "invalid_recurrence", {}),
        ({"until_date": "2026-10-14"}, "invalid_recurrence", {}),
        ({"until_date": "2026-1-1"}, "invalid_recurrence", {}),
        ({"until_date": "2026-11-31"}, "invalid_recurrence", {}),
        ({"recurrence": "once", "until_date": "2026-12-31"}, "invalid_recurrence", {}),
        ({"audience": "everyone"}, "invalid_attendees", {"ids": []}),
        ({"audience": "selected"}, "invalid_attendees", {"ids": []}),
        ({"audience": "selected", "attendee_ids": []}, "invalid_attendees", {"ids": []}),
        (
            {"audience": "selected", "attendee_ids": list(range(1000, 1051))},
            "invalid_attendees",
            {"ids": []},
        ),
        ({"audience": "team", "attendee_ids": [1]}, "invalid_attendees", {"ids": []}),
        ({"call_url": "http://meet.example.com/x"}, "invalid_call_url", {}),
        ({"call_url": "javascript:alert(1)"}, "invalid_call_url", {}),
        ({"call_url": "https://a b"}, "invalid_call_url", {}),
        ({"call_url": "https://meet.example.com/x\n"}, "invalid_call_url", {}),
        ({"call_url": "https://meet.example.com/‮x"}, "invalid_call_url", {}),
        ({"call_url": "https://"}, "invalid_call_url", {}),
        ({"call_url": "https://m.example.com/" + "x" * 479}, "invalid_call_url", {}),
        ({"agenda_md": "x" * 10_001}, "meeting_too_long", {"field": "agenda_md"}),
        ({"doc_path": "product/nowhere"}, "unknown_doc", {}),
    ],
)
async def test_each_invalid_field_has_its_own_code(client, lead, login, changes, code, extra):
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    r = await _create(client, auth, _body(**changes))
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == code, body
    for key, value in extra.items():
        assert body[key] == value, body
    await _nothing_written()


async def test_the_selected_people_must_be_active_humans(client, lead, alice, mk_user, login):
    await _system_user()
    gone = await mk_user("gone", "Gone")
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == gone.id).values(is_active=False))
        system_id = (await db.execute(select(User.id).where(User.is_system.is_(True)))).scalar_one()
        await db.commit()
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    ids = [alice.id, gone.id, system_id, 999_999]
    r = await _create(client, auth, _body(audience="selected", attendee_ids=ids))
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_attendees"
    assert r.json()["ids"] == sorted([gone.id, system_id, 999_999])
    await _nothing_written()


async def test_a_valid_create_stores_what_was_sent(client, lead, alice, bob, login):
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    body = _body(
        title="  1:1 Alice  ",
        kind="one_on_one",
        recurrence="biweekly",
        until_date="2026-12-24",
        audience="selected",
        attendee_ids=[alice.id, lead.id, alice.id],
        call_url="https://meet.google.com/abc-defg-hij",
        agenda_md="x" * 10_000,
    )
    r = await _create(client, auth, body)
    assert r.status_code == 201, r.text
    series = r.json()
    assert series["title"] == "1:1 Alice"
    assert series["call_url"] == "https://meet.google.com/abc-defg-hij"
    assert series["until_date"] == "2026-12-24"
    assert {p["id"] for p in series["attendees"]} == {alice.id, lead.id}
    async with SessionLocal() as db:
        listed = (await db.execute(select(MeetingAttendee.user_id))).scalars().all()
    assert sorted(listed) == sorted([alice.id, lead.id])


async def test_the_zone_defaults_to_the_leads_own(client, lead, login):
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == lead.id).values(timezone="Asia/Kolkata"))
        await db.commit()
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    r = await _create(client, auth, _body(tz=_DROP))
    assert r.status_code == 201, r.text
    assert r.json()["tz"] == "Asia/Kolkata"


async def _doc(path: str, *, visibility: str = "team", archived: bool = False) -> None:
    async with SessionLocal() as db:
        db.add(
            DocPage(
                path=path,
                title=path,
                source="team",
                visibility=visibility,
                archived_at=OCT_10 if archived else None,
            )
        )
        await db.commit()


@pytest.mark.parametrize(
    ("visibility", "archived"), [("team", False), ("lead", False), ("team", True)]
)
async def test_a_docs_page_the_lead_can_see_is_linked(client, lead, login, visibility, archived):
    await _doc("meetings/sync", visibility=visibility, archived=archived)
    with _travel(OCT_10):
        auth = await login(client, lead.username)
    r = await _create(client, auth, _body(doc_path="meetings/sync"))
    assert r.status_code == 201, r.text
    assert r.json()["doc_path"] == "meetings/sync"
