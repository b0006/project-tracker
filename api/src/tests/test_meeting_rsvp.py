"""RSVP and the per-user meeting switches over REST (CAL-04, CAL-05; D-18, D-23, D-35, A6).

An attendee answers Going, Maybe or Can't (with an optional reason) for one occurrence keyed by
its original date, and everyone who sees the meeting sees who is coming. Every change of an
answer writes one `rsvp` row to `meeting_changes` (the organizer's alert source).

Time is pinned with time-machine (ADR 0013) and every login happens inside the travel block.
Moscow is UTC+3 all year, so a weekly Thursday 20:00 Moscow sync is 17:00Z every week.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import time_machine
from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import MeetingChange

NOV_9 = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)  # a Monday, 12:00 Moscow

THURSDAY_SYNC = {
    "title": "Thursday sync",
    "kind": "sync",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-05T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
}


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _auths(client, login, *users, at: datetime = NOV_9) -> list[dict]:
    with _travel(at):
        return [await login(client, u.username) for u in users]


async def _make(client, auth, body=THURSDAY_SYNC, *, at: datetime = NOV_9) -> dict:
    with _travel(at):
        r = await client.post("/api/v1/meetings", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _call(client, method: str, auth, path: str, *, at: datetime = NOV_9, **kwargs):
    with _travel(at):
        return await client.request(method, f"/api/v1{path}", headers=auth, **kwargs)


async def _rsvp_changes(meeting_id: int) -> list[MeetingChange]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(MeetingChange)
            .where(MeetingChange.meeting_id == meeting_id, MeetingChange.kind == "rsvp")
            .order_by(MeetingChange.id)
        )
        return list(rows.scalars())


def _rsvp_path(meeting: dict | int, day: str) -> str:
    meeting_id = meeting if isinstance(meeting, int) else meeting["id"]
    return f"/meetings/{meeting_id}/occurrences/{day}/rsvp"


async def test_tracer_attendee_answers_going_lead_sees_who_is_coming(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    path = _rsvp_path(meeting, "2026-11-12")

    r = await _call(client, "PUT", alice_auth, path, json={"response": "going"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["occurrence_date"] == "2026-11-12"
    assert body["my_rsvp"] == "going"
    assert body["rsvp_counts"] == {"going": 1, "maybe": 0, "cant": 0, "none": 1}

    r = await _call(
        client, "GET", lead_auth, "/meetings/{}/occurrences/2026-11-12".format(meeting["id"])
    )
    assert r.status_code == 200, r.text
    answers = {a["user"]["id"]: (a["response"], a["reason"]) for a in r.json()["attendees"]}
    assert answers == {alice.id: ("going", None), lead.id: (None, None)}
    assert r.json()["my_rsvp"] is None

    changes = await _rsvp_changes(meeting["id"])
    assert [(c.actor_id, c.occurrence_date, c.payload_json) for c in changes] == [
        (alice.id, date(2026, 11, 12), {"user_id": alice.id, "from": None, "to": "going"})
    ]

    r = await _call(client, "DELETE", alice_auth, path)
    assert r.status_code == 200, r.text
    assert r.json()["my_rsvp"] is None
    assert r.json()["rsvp_counts"] == {"going": 0, "maybe": 0, "cant": 0, "none": 2}
    changes = await _rsvp_changes(meeting["id"])
    assert [c.payload_json for c in changes][1:] == [
        {"user_id": alice.id, "from": "going", "to": None}
    ]
