"""Meeting notices in the bell (CAL-05, D-21, U35): `notification_service.notify_user` writes an
event-less notice with one of the five meeting reasons, its `meeting_id` and a `payload`; the
recipient's `GET /api/v1/notifications` serves it with `event: null`, its `link`, a `meeting`
summary (id, title, call link, zone, recurrence) and the payload, all loaded in one IN query per
kind. The worker's `meeting_notify` job (07-11) is the only production caller."""

from __future__ import annotations

from datetime import UTC, datetime

from httpx import AsyncClient

from src.core.db import SessionLocal
from src.models import User
from src.services import meeting_service
from src.services.notification_service import MEETING_REMINDER, notify_user

NOV_9 = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)
DAY = "2026-11-12"

SYNC = {
    "title": "Thursday sync",
    "kind": "sync",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-05T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
    "call_url": "https://meet.example.com/sync",
}


async def _meeting(lead_id: int, **overrides) -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, lead_id)
        meeting = await meeting_service.create_meeting(
            db, actor=actor, data=dict(SYNC, **overrides), now=NOV_9
        )
        await db.commit()
        return meeting.id


async def _notify(user_id: int, **kwargs) -> int:
    async with SessionLocal() as db:
        note = await notify_user(db, user_id=user_id, **kwargs)
        await db.commit()
        return note.id


async def test_tracer_meeting_reminder_reaches_the_bell_with_its_meeting(
    client: AsyncClient, lead, alice, alice_auth, bob_auth
):
    meeting_id = await _meeting(lead.id)
    payload = {"occurrence_date": DAY, "start": "2026-11-12T17:00:00Z", "lead": "15m"}
    note_id = await _notify(
        alice.id,
        reason=MEETING_REMINDER,
        link=f"/meetings?occ={meeting_id}:{DAY}",
        meeting_id=meeting_id,
        payload=payload,
    )

    r = await client.get("/api/v1/notifications", headers=alice_auth)
    assert r.status_code == 200, r.text
    (row,) = r.json()
    assert row["id"] == note_id
    assert row["reason"] == "meeting_reminder"
    assert row["event_id"] is None
    assert row["event"] is None
    assert row["link"] == f"/meetings?occ={meeting_id}:{DAY}"
    assert row["subject_user"] is None
    assert row["meeting"] == {
        "id": meeting_id,
        "title": "Thursday sync",
        "call_url": "https://meet.example.com/sync",
        "tz": "Europe/Moscow",
        "recurrence": "weekly",
    }
    assert row["payload"] == payload
    assert row["payload"]["lead"] == "15m"
    count = await client.get("/api/v1/notifications/unread-count", headers=alice_auth)
    assert count.json()["count"] == 1
    # Nobody else sees it.
    assert (await client.get("/api/v1/notifications", headers=bob_auth)).json() == []
