"""The Telegram DM sender (Phase 6, TG-02, TG-04; D-05, D-08..D-10): a bell notice that needs
someone reaches their Telegram as one escaped, linked DM on the next worker tick, while the bell
row stays exactly as it was.

Every Telegram client here runs on the fake Bot API (`telegram_helpers`, `httpx.MockTransport`):
no test reaches the network. Time is pinned at 12:00 Moscow time on a Wednesday (outside the
quiet hours that 06-09 adds, and no Friday job in the tick); REST calls and sign-ins run inside
`_travel(...)` so the notices carry that time.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import Notification, OutboundTelegram, User
from src.services import telegram_service
from src.worker import loop
from src.worker import telegram as tg_worker

from .telegram_helpers import FakeBotApi, tg_client
from .test_reports import _travel

NOW = datetime(2026, 11, 11, 9, tzinfo=UTC)  # 12:00 Moscow time, a Wednesday
BASE = "https://tracker.example"
MEMBER_CHAT = 4242
HOSTILE = "Fix <script> & \"x\" 'y'"


@pytest.fixture(autouse=True)
def _fresh_process_state(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test is a fresh worker process with a temp heartbeat and a known public URL."""
    monkeypatch.setattr(tg_worker, "_webhook_cleared", False)
    monkeypatch.setattr(tg_worker, "_getme_at", None)
    monkeypatch.setattr(tg_worker, "_conflict_warned_at", None)
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))
    monkeypatch.setattr(settings, "PUBLIC_UI_URL", BASE)


async def seed_state() -> None:
    """Create the `telegram_state` row as migration 0016 does on a real box (watermark at the
    current top notice). Under the `create_all` test schema it would otherwise be created on the
    first fan-out, after the test's notices, and skip them."""
    async with SessionLocal() as db:
        await telegram_service.state(db)
        await db.commit()


async def link(user: User, chat_id: int, *, notify: bool = True) -> None:
    """Bind `user`'s Telegram chat as the poll would have."""
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.telegram_chat_id = chat_id
        u.telegram_username = f"tg_{user.username}"
        u.telegram_linked_at = NOW
        u.telegram_notify = notify
        await db.commit()


async def tick(api: FakeBotApi | None, *, now: datetime = NOW) -> loop.TickResult:
    client = None if api is None else tg_client(api)
    try:
        with _travel(now):
            return await loop.tick(
                now=now, session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
            )
    finally:
        if client is not None:
            await client.aclose()


async def dm_rows() -> list[OutboundTelegram]:
    async with SessionLocal() as db:
        return list(
            (await db.execute(select(OutboundTelegram).order_by(OutboundTelegram.id)))
            .scalars()
            .all()
        )


async def test_tracer_assignment_becomes_a_dm(client, lead, member, login):
    await seed_state()
    await link(member, MEMBER_CHAT)
    with _travel(NOW):
        auth = await login(client, lead.username)
        r = await client.post(
            "/api/v1/tickets",
            json={"title": HOSTILE, "area": "BACKEND", "assignees": [member.id]},
            headers=auth,
        )
    assert r.status_code == 201, r.text
    key = f"UL-{r.json()['id']}"
    async with SessionLocal() as db:
        bell_before = [
            (n.id, n.user_id, n.event_id, n.reason, n.link, n.read_at, n.created_at)
            for n in (await db.execute(select(Notification).order_by(Notification.id))).scalars()
        ]

    api = FakeBotApi()
    result = await tick(api)

    assert result.ok is True
    (msg,) = api.sent_to(MEMBER_CHAT)
    assert msg["parse_mode"] == "HTML"
    assert msg["link_preview_options"] == {"is_disabled": True}
    text = msg["text"]
    assert text.startswith("<b>Assigned to you</b>")
    assert f'<a href="{BASE}/tickets/{key}">{key}</a>' in text
    assert "Fix &lt;script&gt; &amp; \"x\" 'y'" in text
    assert "<script>" not in text
    assert text.endswith("— Lead")
    (row,) = await dm_rows()
    assert row.kind == "dm"
    assert row.user_id == member.id
    assert row.dedupe_key == f"n:{row.notification_id}"
    assert row.status == "sent"
    assert row.sent_at == NOW
    assert row.body_html is None
    assert row.attempts == 1
    # The bell is the source and is untouched: the member's `assigned` notice is still there.
    async with SessionLocal() as db:
        bell_after = [
            (n.id, n.user_id, n.event_id, n.reason, n.link, n.read_at, n.created_at)
            for n in (await db.execute(select(Notification).order_by(Notification.id))).scalars()
        ]
    assert bell_after == bell_before
    assert [(b[1], b[3]) for b in bell_after] == [(member.id, "assigned")]
    assert row.notification_id == bell_after[0][0]

    # The next tick sends nothing again.
    await tick(api, now=NOW.replace(second=5))
    assert len(api.sent_to(MEMBER_CHAT)) == 1
