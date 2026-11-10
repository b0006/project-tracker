"""The leads' `member_joined` bell notice (AUTH-PL-06, D-21, D-32): when someone registers
themselves, every active lead's bell names who it was and links to their row on the Users page.
`notification_service.notify_leads_member_joined` writes it; the bell REST serves it with
`event: null`, its link and `subject_user`."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from src.core.db import SessionLocal
from src.models import Notification, User
from src.services import notification_service, user_service
from src.services.notification_service import MEMBER_JOINED


async def _count_for(user_id: int) -> int:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(func.count())
                .select_from(Notification)
                .where(Notification.user_id == user_id)
            )
        ).scalar_one()


async def _set(user_id: int, **values) -> None:
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        for key, value in values.items():
            setattr(user, key, value)
        await db.commit()


async def test_tracer_every_active_lead_gets_one_notice_naming_the_new_member(
    client: AsyncClient, mk_user, login
):
    lead_a = await mk_user("lena", "Lena", role="lead")
    lead_b = await mk_user("oleg", "Oleg", role="lead")
    gone_lead = await mk_user("pavel", "Pavel", role="lead")
    await _set(gone_lead.id, is_active=False)
    member = await mk_user("ivan", "Ivan")
    newcomer = await mk_user("masha", "Masha Petrova")
    await _set(newcomer.id, github_login="masha-p")
    async with SessionLocal() as db:
        # Promote the built-in GitHub account to lead so the `is_system` filter is what keeps it out.
        system = await user_service.github_system_user(db)
        system.role = "lead"
        await db.commit()
        system_id = system.id

    async with SessionLocal() as db:
        subject = await db.get(User, newcomer.id)
        sent = await notification_service.notify_leads_member_joined(db, subject=subject)
        await db.commit()
    assert sent == 2

    for lead in (lead_a, lead_b):
        auth = await login(client, lead.username)
        r = await client.get("/api/v1/notifications", headers=auth)
        assert r.status_code == 200, r.text
        rows = r.json()
        assert len(rows) == 1
        row = rows[0]
        assert row["user_id"] == lead.id
        assert row["reason"] == "member_joined"
        assert row["event_id"] is None
        assert row["event"] is None
        assert row["link"] == f"/users?user={newcomer.id}"
        assert row["read_at"] is None
        assert row["subject_user"] == {
            "id": newcomer.id,
            "username": "masha",
            "name": "Masha Petrova",
            "github_login": "masha-p",
        }
        count = await client.get("/api/v1/notifications/unread-count", headers=auth)
        assert count.json()["count"] == 1

    for nobody in (gone_lead.id, system_id, member.id, newcomer.id):
        assert await _count_for(nobody) == 0
    member_auth = await login(client, member.username)
    assert (await client.get("/api/v1/notifications", headers=member_auth)).json() == []


async def test_ticket_and_reminder_rows_carry_no_subject_user(
    client: AsyncClient, alice, alice_auth
):
    async with SessionLocal() as db:
        await notification_service.notify_user(
            db, user_id=alice.id, reason=notification_service.REPORT_REMINDER, link="/report"
        )
        await db.commit()
    rows = (await client.get("/api/v1/notifications", headers=alice_auth)).json()
    assert len(rows) == 1
    assert rows[0]["subject_user"] is None


async def test_the_new_members_row_going_away_leaves_the_notice_with_no_subject(
    client: AsyncClient, lead, lead_auth, mk_user
):
    """The subject FK is ON DELETE SET NULL (migration 0015): the lead keeps the notice, and the
    bell serves it with `subject_user` null rather than dropping or failing it."""
    newcomer = await mk_user("masha", "Masha")
    async with SessionLocal() as db:
        subject = await db.get(User, newcomer.id)
        assert await notification_service.notify_leads_member_joined(db, subject=subject) == 1
        await db.commit()
    async with SessionLocal() as db:
        await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": newcomer.id})
        await db.commit()

    rows = (await client.get("/api/v1/notifications", headers=lead_auth)).json()
    assert len(rows) == 1
    assert rows[0]["reason"] == "member_joined"
    assert rows[0]["link"] == f"/users?user={newcomer.id}"
    assert rows[0]["subject_user"] is None


@pytest.mark.parametrize("reason", ["watching", "mention", "assigned", ""])
async def test_notify_user_with_a_subject_still_refuses_other_reasons(lead, reason: str):
    async with SessionLocal() as db:
        with pytest.raises(ValueError, match="does not send"):
            await notification_service.notify_user(
                db, user_id=lead.id, reason=reason, link="/users", subject_user_id=lead.id
            )
        await db.commit()
    assert await _count_for(lead.id) == 0


async def test_the_test_db_check_lets_member_joined_through_and_nothing_else(lead):
    """The conftest schema (create_all from the model) holds the notifications CHECK (widened
    by the flow migration for `daily_reminder`, D-16, and by the calendar migration for the five
    meeting reasons, Phase 7 D-21): an event-less `member_joined` row flushes, an event-less
    `watching` row is refused."""
    async with SessionLocal() as db:
        ddl = (
            await db.execute(
                text(
                    "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'notifications'"
                )
            )
        ).scalar_one()
        assert (
            "reason IN ('report_reminder', 'member_joined', 'daily_reminder', 'meeting_created', "
            "'meeting_changed', 'meeting_cancelled', 'meeting_reminder', 'meeting_rsvp')"
        ) in ddl
        db.add(Notification(user_id=lead.id, event_id=None, reason=MEMBER_JOINED))
        await db.flush()
        db.add(Notification(user_id=lead.id, event_id=None, reason="watching"))
        with pytest.raises(IntegrityError, match="CHECK"):
            await db.flush()
        await db.rollback()
    assert await _count_for(lead.id) == 0
