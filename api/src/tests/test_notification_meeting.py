"""Meeting notices in the bell (CAL-05, D-21, U35): `notification_service.notify_user` writes an
event-less notice with one of the five meeting reasons, its `meeting_id` and a `payload`; the
recipient's `GET /api/v1/notifications` serves it with `event: null`, its `link`, a `meeting`
summary (id, title, call link, zone, recurrence) and the payload, all loaded in one IN query per
kind. The worker's `meeting_notify` job (07-11) is the only production caller."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import event, func, select

from src.core.db import SessionLocal, engine
from src.models import Notification, User
from src.services import meeting_service
from src.services.notification_service import (
    MEETING_CHANGED,
    MEETING_REASONS,
    MEETING_REMINDER,
    MEETING_RSVP,
    REPORT_REMINDER,
    notify_user,
)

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


@pytest.mark.parametrize("reason", sorted(MEETING_REASONS))
async def test_every_meeting_reason_can_be_written_and_read(
    client: AsyncClient, lead, alice, alice_auth, reason
):
    meeting_id = await _meeting(lead.id)
    await _notify(
        alice.id,
        reason=reason,
        link=f"/meetings?occ={meeting_id}:{DAY}",
        meeting_id=meeting_id,
        payload={"occurrence_date": DAY},
    )
    (row,) = (await client.get("/api/v1/notifications", headers=alice_auth)).json()
    assert row["reason"] == reason
    assert row["meeting"]["id"] == meeting_id
    assert row["payload"] == {"occurrence_date": DAY}


async def test_a_ticket_reason_without_an_event_is_refused(lead, alice):
    meeting_id = await _meeting(lead.id)
    async with SessionLocal() as db:
        with pytest.raises(ValueError, match="does not send"):
            await notify_user(
                db,
                user_id=alice.id,
                reason="assigned",
                link="/meetings",
                meeting_id=meeting_id,
                payload={"occurrence_date": DAY},
            )
        await db.rollback()
    async with SessionLocal() as db:
        count = (await db.execute(select(func.count()).select_from(Notification))).scalar_one()
    assert count == 0


async def test_a_notice_with_no_meeting_reads_meeting_null(
    client: AsyncClient, alice, bob, alice_auth
):
    """An RSVP alert whose meeting is gone (SET NULL) still names who answered; an older
    event-less notice carries neither meeting nor payload."""
    await _notify(
        alice.id,
        reason=MEETING_RSVP,
        link="/meetings",
        subject_user_id=bob.id,
        payload={"occurrence_date": DAY, "response": "cant"},
    )
    await _notify(alice.id, reason=REPORT_REMINDER, link="/report")
    rows = {
        r["reason"]: r
        for r in (await client.get("/api/v1/notifications", headers=alice_auth)).json()
    }
    assert rows["meeting_rsvp"]["meeting"] is None
    assert rows["meeting_rsvp"]["subject_user"]["username"] == bob.username
    assert rows["meeting_rsvp"]["payload"] == {"occurrence_date": DAY, "response": "cant"}
    assert rows["report_reminder"]["meeting"] is None
    assert rows["report_reminder"]["payload"] is None


async def _bell_queries(client: AsyncClient, auth) -> tuple[int, int]:
    count = 0

    def _count_one(*_args, **_kwargs):
        nonlocal count
        count += 1

    event.listen(engine.sync_engine, "before_cursor_execute", _count_one)
    try:
        r = await client.get("/api/v1/notifications", headers=auth)
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", _count_one)
    assert r.status_code == 200, r.text
    return count, len(r.json())


async def test_the_bell_loads_meetings_in_one_query(client: AsyncClient, lead, alice, alice_auth):
    """No N+1: one meeting notice and thirty, over many meetings, cost the same queries."""
    first = await _meeting(lead.id)
    await _notify(alice.id, reason=MEETING_REMINDER, link="/meetings", meeting_id=first)
    one, shown = await _bell_queries(client, alice_auth)
    assert shown == 1
    for i in range(29):
        meeting_id = await _meeting(lead.id, title=f"Sync {i}")
        await _notify(
            alice.id,
            reason=MEETING_CHANGED,
            link=f"/meetings?occ={meeting_id}:{DAY}",
            meeting_id=meeting_id,
            payload={"occurrence_date": DAY},
        )
    thirty, shown = await _bell_queries(client, alice_auth)
    assert shown == 30
    assert thirty == one
