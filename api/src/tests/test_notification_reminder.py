"""The Friday report reminder is a bell notice with no ticket behind it (REP-05, D-06 as amended):
`notification_service.notify_user` writes it, the bell REST lists, counts and marks it read, and
ticket notifications keep their event exactly as before."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from src.core.db import SessionLocal
from src.models import Notification
from src.services import notification_service
from src.services.notification_service import REPORT_REMINDER, notify_user

from .conftest import _make_sub_lead


async def _remind(user_id: int) -> int:
    async with SessionLocal() as db:
        note = await notify_user(db, user_id=user_id, reason=REPORT_REMINDER, link="/report")
        assert note.id is not None  # flushed by the service
        await db.commit()
        return note.id


async def _count() -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(Notification))).scalar_one()


async def test_reminder_lands_in_the_members_bell_and_can_be_marked_read(
    client: AsyncClient, alice, alice_auth, bob, bob_auth
):
    note_id = await _remind(alice.id)

    inbox = await client.get("/api/v1/notifications", headers=alice_auth)
    assert inbox.status_code == 200, inbox.text
    rows = inbox.json()
    assert len(rows) == 1
    row = rows[0]
    assert row["id"] == note_id
    assert row["user_id"] == alice.id
    assert row["event_id"] is None
    assert row["event"] is None
    assert row["link"] == "/report"
    assert row["reason"] == "report_reminder"
    assert row["read_at"] is None

    unread = await client.get("/api/v1/notifications?unread=true", headers=alice_auth)
    assert [n["id"] for n in unread.json()] == [note_id]
    count = await client.get("/api/v1/notifications/unread-count", headers=alice_auth)
    assert count.json()["count"] == 1

    # Bob sees nothing of it.
    assert (await client.get("/api/v1/notifications", headers=bob_auth)).json() == []
    bob_count = await client.get("/api/v1/notifications/unread-count", headers=bob_auth)
    assert bob_count.json()["count"] == 0

    r = await client.post("/api/v1/notifications/read", json={"ids": [note_id]}, headers=alice_auth)
    assert r.status_code == 204
    count = await client.get("/api/v1/notifications/unread-count", headers=alice_auth)
    assert count.json()["count"] == 0
    read = (await client.get("/api/v1/notifications?unread=false", headers=alice_auth)).json()
    assert [n["id"] for n in read] == [note_id]
    assert read[0]["read_at"] is not None


async def test_read_all_covers_the_reminder(client: AsyncClient, alice, alice_auth):
    await _remind(alice.id)
    r = await client.post("/api/v1/notifications/read-all", headers=alice_auth)
    assert r.status_code == 204
    count = await client.get("/api/v1/notifications/unread-count", headers=alice_auth)
    assert count.json()["count"] == 0


async def test_ticket_notifications_keep_their_event_beside_a_reminder(
    client: AsyncClient, alice, alice_auth, bob, bob_auth
):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(bob)
    r = await client.post(
        "/api/v1/tickets",
        json={"title": "Wire the bell", "area": "BACKEND", "assignees": [alice.id]},
        headers=bob_auth,
    )
    assert r.status_code == 201, r.text
    ticket_id = r.json()["id"]
    await _remind(alice.id)

    rows = (await client.get("/api/v1/notifications", headers=alice_auth)).json()
    assert len(rows) == 2
    by_reason = {n["reason"]: n for n in rows}
    ticket_row = by_reason["assigned"]
    assert ticket_row["event"]["kind"] == "CREATE"
    assert ticket_row["event"]["ticket_id"] == ticket_id
    assert ticket_row["event"]["ticket_key"] == f"UL-{ticket_id}"
    assert ticket_row["event_id"] == ticket_row["event"]["id"]
    assert ticket_row["link"] is None
    assert by_reason["report_reminder"]["event"] is None
    count = await client.get("/api/v1/notifications/unread-count", headers=alice_auth)
    assert count.json()["count"] == 2


@pytest.mark.parametrize("reason", ["watching", "mention", "assigned", ""])
async def test_notify_user_refuses_other_reasons_and_writes_nothing(alice, reason: str):
    async with SessionLocal() as db:
        with pytest.raises(ValueError, match="does not send"):
            await notification_service.notify_user(
                db, user_id=alice.id, reason=reason, link="/report"
            )
        await db.commit()
    assert await _count() == 0


async def test_the_check_refuses_an_eventless_row_for_another_reason(alice):
    """Defence in depth: the CHECK (model + migration 0012) holds even past the service."""
    async with SessionLocal() as db:
        db.add(Notification(user_id=alice.id, event_id=None, reason="watching"))
        with pytest.raises(IntegrityError, match="CHECK"):
            await db.flush()
        await db.rollback()
    assert await _count() == 0
