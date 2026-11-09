"""Lead edits of the meeting calendar over REST (CAL-01, CAL-02; D-08, D-10..D-12, D-14, D-32,
D-35, A17): move, skip and restore one occurrence, edit the series with the loaded revision and
the re-key `orphaned` counts, and cancel a series.

Time is pinned with time-machine (ADR 0013) and every login happens inside the travel block.
Moscow is UTC+3 all year, so a weekly Thursday 20:00 Moscow sync is 17:00Z every week.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import time_machine
from sqlalchemy import func, select

from src.core.db import SessionLocal
from src.models import MeetingChange, MeetingException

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


async def _changes(meeting_id: int) -> list[MeetingChange]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(MeetingChange)
            .where(MeetingChange.meeting_id == meeting_id)
            .order_by(MeetingChange.id)
        )
        return list(rows.scalars())


async def _count(model) -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(model))).scalar_one()


def _exception_path(meeting: dict, day: str) -> str:
    return f"/meetings/{meeting['id']}/occurrences/{day}/exception"


WINDOW = {"from": "2026-11-09", "to": "2026-11-20"}


async def test_tracer_lead_moves_one_occurrence_attendees_see_it_moved(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    meeting = await _make(client, lead_auth)
    path = _exception_path(meeting, "2026-11-12")

    r = await _call(
        client, "PUT", lead_auth, path, json={"action": "move", "start_local": "2026-11-13T20:00"}
    )
    assert r.status_code == 200, r.text
    moved = r.json()
    assert moved["occurrence_date"] == "2026-11-12"
    assert moved["status"] == "moved"
    assert moved["start"] == "2026-11-13T17:00:00Z"
    assert moved["start_local"] == "2026-11-13T20:00"

    r = await _call(client, "GET", alice_auth, "/meetings", params=WINDOW)
    assert r.status_code == 200, r.text
    rows = {row["occurrence_date"]: row for row in r.json()}
    assert set(rows) == {"2026-11-12", "2026-11-19"}
    assert rows["2026-11-12"]["start"] == "2026-11-13T17:00:00Z"
    assert rows["2026-11-12"]["end"] == "2026-11-13T18:00:00Z"
    assert rows["2026-11-12"]["status"] == "moved"
    assert rows["2026-11-12"]["moved_from"] == "2026-11-12T17:00:00Z"
    assert rows["2026-11-19"]["start"] == "2026-11-19T17:00:00Z"
    assert rows["2026-11-19"]["status"] == "scheduled"
    assert rows["2026-11-19"]["moved_from"] is None

    changes = await _changes(meeting["id"])
    assert [(c.kind, c.actor_id, c.occurrence_date) for c in changes] == [
        ("create", lead.id, None),
        ("move", lead.id, date(2026, 11, 12)),
    ]
    assert changes[1].payload_json == {
        "from_start": "2026-11-12T17:00:00Z",
        "to_start": "2026-11-13T17:00:00Z",
        "duration_min": 60,
    }

    r = await _call(client, "DELETE", lead_auth, path)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "scheduled"
    assert r.json()["start"] == "2026-11-12T17:00:00Z"
    rows = {
        row["occurrence_date"]: row
        for row in (await _call(client, "GET", alice_auth, "/meetings", params=WINDOW)).json()
    }
    assert rows["2026-11-12"]["status"] == "scheduled"
    assert rows["2026-11-12"]["start"] == "2026-11-12T17:00:00Z"
    assert rows["2026-11-12"]["moved_from"] is None

    changes = await _changes(meeting["id"])
    assert [c.kind for c in changes] == ["create", "move", "restore"]
    assert changes[2].occurrence_date == date(2026, 11, 12)
    assert changes[2].payload_json == {
        "from_start": "2026-11-13T17:00:00Z",
        "to_start": "2026-11-12T17:00:00Z",
        "was": "move",
    }
    assert await _count(MeetingException) == 0
