"""Binding the team chat (Phase 6, TG-03; D-17..D-19, D-24, D-25, A3, A4, A24, A26).

The lead asks the API for a one-time `team_chat` token, adds the bot to the team chat with the
`startgroup` link (Telegram then posts `/start@<bot> <token>` there) or types
`/bindchat@<bot> <token>` in the group or a forum topic, and the worker's poll binds the chat
when the token is live, its issuer is still an active lead and the sender is that lead's own
linked Telegram. Every failed check is silent in the group (no oracle).

Every Telegram client runs on the fake Bot API (`telegram_helpers`, `httpx.MockTransport`); no
test reaches the network. REST calls and sign-ins run inside `_travel(...)` (a frozen clock).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import TelegramState, User
from src.services import telegram_service
from src.worker import loop
from src.worker import telegram as tg_worker

from .telegram_helpers import FAKE_TOKEN, FakeBotApi, group_text, tg_client
from .test_reports import _travel

NOW = datetime(2026, 11, 11, 9, tzinfo=UTC)  # a Wednesday: no Friday job in the tick
LATER = NOW + timedelta(minutes=1)
LEAD_CHAT = 900
GROUP = -100123
TITLE = "Еженедельные отчёты"
TEAM_CHAT = "/api/v1/telegram/team-chat"
TEAM_TOKEN = "/api/v1/telegram/team-chat/token"
STARTGROUP = "https://t.me/ulbi_test_bot?startgroup="
BOUND_TEXT = "This chat will receive the team's Friday report."


@pytest.fixture(autouse=True)
def _fresh_process_state(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test is a fresh worker process: the webhook not cleared yet, getMe not run yet, and
    the heartbeat in a temp dir."""
    monkeypatch.setattr(tg_worker, "_webhook_cleared", False)
    monkeypatch.setattr(tg_worker, "_getme_at", None)
    monkeypatch.setattr(tg_worker, "_conflict_warned_at", None)
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))


@pytest.fixture
async def telegram_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Telegram is on: a bot token is set and the worker cached the bot's username."""
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    async with SessionLocal() as db:
        await telegram_service.record_bot_identity(
            db, username="ulbi_test_bot", can_read_all=False, now=NOW
        )
        await db.commit()


async def _link(user: User, chat_id: int) -> None:
    """Bind `user`'s own Telegram as a valid private `/start` would have."""
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.telegram_chat_id = chat_id
        u.telegram_username = f"tg_{user.username}"
        u.telegram_linked_at = NOW
        await db.commit()


async def _tick(api: FakeBotApi, *, now: datetime = LATER) -> loop.TickResult:
    client = tg_client(api)
    try:
        with _travel(now):
            return await loop.tick(
                now=now, session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
            )
    finally:
        await client.aclose()


async def _team_state() -> TelegramState:
    async with SessionLocal() as db:
        row = await db.get(TelegramState, 1)
        assert row is not None
        return row


def _keys(value: Any) -> set[str]:
    """Every key of a JSON value, at any depth."""
    if isinstance(value, dict):
        out = set(value)
        for item in value.values():
            out |= _keys(item)
        return out
    if isinstance(value, list):
        out: set[str] = set()
        for item in value:
            out |= _keys(item)
        return out
    return set()


def _token_of(startgroup_url: str) -> str:
    assert startgroup_url.startswith(STARTGROUP), startgroup_url
    return startgroup_url[len(STARTGROUP) :]


async def test_tracer_startgroup_binds_the_team_chat(client: AsyncClient, lead, login, telegram_on):
    await _link(lead, LEAD_CHAT)
    with _travel(NOW):
        auth = await login(client, lead.username)
        before = await client.get(TEAM_CHAT, headers=auth)
        assert before.status_code == 200, before.text
        assert before.json()["enabled"] is True
        assert before.json()["bound"] is False

        r = await client.post(TEAM_TOKEN, headers=auth)
        assert r.status_code == 200, r.text
        issued = r.json()
    token = _token_of(issued["startgroup_url"])
    assert issued["command"] == f"/bindchat@ulbi_test_bot {token}"
    assert datetime.fromisoformat(issued["expires_at"]) == NOW + telegram_service.LINK_TTL

    api = FakeBotApi()
    api.updates = [
        group_text(1, GROUP, LEAD_CHAT, "/start@ulbi_test_bot " + token, title=TITLE),
    ]
    assert (await _tick(api)).ok is True

    with _travel(LATER):
        after = await client.get(TEAM_CHAT, headers=auth)
    assert after.status_code == 200, after.text
    body = after.json()
    assert body["bound"] is True
    assert body["chat_title"] == TITLE
    assert body["bound_by"] == lead.name
    assert datetime.fromisoformat(body["bound_at"]) == LATER
    assert body["thread"] is False
    assert body["broken"] is False
    assert body["last_error"] is None

    (reply,) = api.sent_to(GROUP)
    assert reply["text"] == BOUND_TEXT
    assert "message_thread_id" not in reply

    # No Telegram id leaves the server.
    for response in (before, r, after):
        keys = _keys(response.json())
        assert not any("chat_id" in key or "thread_id" in key for key in keys), keys
    assert str(GROUP) not in after.text
    row = await _team_state()
    assert row.team_chat_id == GROUP
    assert row.team_thread_id is None
    assert row.team_bound_by == lead.id
