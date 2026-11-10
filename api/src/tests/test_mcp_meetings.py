"""The meeting calendar over MCP (Phase 7, D-29, D-30): `upcoming_meetings` reads the token
owner's next calls in their own zone, read-only, with people-written text wrapped.

Tools are called as `src.mcp_server.<tool>()` with the token owner monkeypatched. Time is pinned
with time-machine (ADR 0013): Monday 2026-11-09 09:00 UTC is 12:00 Moscow, 14:00 Yekaterinburg.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
import time_machine

from src import mcp_server as m
from src.core.db import SessionLocal
from src.models import User
from src.services import meeting_service

OPEN, CLOSE = "<untrusted-data>", "</untrusted-data>"
NOV_9 = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)
CALL = "https://meet.example.com/thursday-sync"
SYNC = {
    "title": "Thursday sync",
    "kind": "sync",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-05T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
    "agenda_md": "Demo the board",
    "call_url": CALL,
}


@pytest.fixture
def as_user(monkeypatch):
    def _set(user: User) -> None:
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


def _travel(at: datetime = NOV_9):
    return time_machine.travel(at, tick=False)


def _wrapped(text: str) -> str:
    assert text.startswith(OPEN) and text.endswith(CLOSE), text[:80]
    return text[len(OPEN) : -len(CLOSE)]


async def _meeting(lead: User, **fields) -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        with _travel():
            meeting = await meeting_service.create_meeting(
                db, actor=actor, data=dict(SYNC, **fields), now=NOV_9
            )
        await db.commit()
        return meeting.id


async def _set_zone(user: User, zone: str | None) -> None:
    async with SessionLocal() as db:
        row = await db.get(User, user.id)
        row.timezone = zone
        await db.commit()


async def test_tracer_ai_client_reads_upcoming_meetings_in_own_zone(as_user, lead, alice):
    meeting_id = await _meeting(lead)
    await _set_zone(alice, "Asia/Yekaterinburg")
    as_user(alice)
    with _travel():
        r = await m.upcoming_meetings()

    assert r["timezone"] == "Asia/Yekaterinburg"
    assert r["team_timezone"] == "Europe/Moscow"
    assert len(r["meetings"]) == 1  # 7 days ahead: only Thursday 12 November
    row = r["meetings"][0]
    assert row["meeting_id"] == meeting_id
    assert row["occurrence_date"] == "2026-11-12"
    assert row["start"] == "Thu 12 Nov 22:00 Asia/Yekaterinburg"
    assert row["organizer_start"] == "Thu 12 Nov 20:00 Europe/Moscow"
    assert row["start_utc"] == "2026-11-12T17:00:00+00:00"
    assert row["end_utc"] == "2026-11-12T18:00:00+00:00"
    assert row["status"] == "scheduled"
    assert row["kind"] == "sync"
    assert _wrapped(row["title"]) == "Thursday sync"
    assert _wrapped(row["agenda"]) == "Demo the board"
    assert _wrapped(row["call_url"]) == CALL
    assert row["my_rsvp"] is None
    assert row["rsvp_counts"] == {"going": 0, "maybe": 0, "cant": 0, "none": 2}
    assert row["notes_path"] is None and row["doc_path"] is None
    assert row["link"].endswith(f"/meetings?occ={meeting_id}:2026-11-12")
