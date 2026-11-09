"""The bot's long poll in the worker (Phase 6, TG-01, TG-04; D-13..D-16, D-27): a member's one-time
token sent as `/start TOKEN` binds their Telegram chat on the next tick, with the offset stored in
the same transaction and one reply after the commit; the step never hurts the tick.

Every Telegram client here runs on the fake Bot API (`telegram_helpers`, `httpx.MockTransport`):
no test reaches the network. Ticks are driven directly with a pinned clock (ADR 0013).
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import hash_secret
from src.models import TelegramLinkToken, TelegramState, User
from src.services import telegram_service
from src.worker import loop
from src.worker import telegram as tg_worker

from .telegram_helpers import FakeBotApi, private_text, tg_client
from .test_reports import _travel

NOW = datetime(2026, 11, 11, 9, tzinfo=UTC)  # a Wednesday: no Friday job in the tick
CHAT = 777


@pytest.fixture
def heartbeat(tmp_path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "worker.heartbeat"
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(path))
    return path


@pytest.fixture(autouse=True)
def _fresh_process_state(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test is a fresh worker process: the webhook not cleared yet, getMe not run yet."""
    monkeypatch.setattr(tg_worker, "_webhook_cleared", False)
    monkeypatch.setattr(tg_worker, "_getme_at", None)


async def _token_for(user: User, *, now: datetime = NOW) -> str:
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        issued = await telegram_service.issue_link_token(db, user=u, purpose="user_link", now=now)
        await db.commit()
        return issued.token


async def _tick(api: FakeBotApi | None, *, now: datetime = NOW) -> loop.TickResult:
    client = None if api is None else tg_client(api)
    try:
        with _travel(now):
            return await loop.tick(
                now=now, session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
            )
    finally:
        if client is not None:
            await client.aclose()


async def _state() -> TelegramState | None:
    async with SessionLocal() as db:
        return await db.get(TelegramState, 1)


async def test_tracer_start_token_binds_the_chat_on_the_next_tick(member, heartbeat):
    token = await _token_for(member)
    api = FakeBotApi()
    api.updates = [private_text(1, CHAT, "/start " + token, username="ivan_tg")]

    result = await _tick(api)

    assert result.ok is True
    async with SessionLocal() as db:
        user = await db.get(User, member.id)
        assert user.telegram_chat_id == CHAT
        assert user.telegram_username == "ivan_tg"
        assert user.telegram_linked_at == NOW
        assert user.telegram_notify is True
        link = (
            await db.execute(
                select(TelegramLinkToken).where(TelegramLinkToken.token_hash == hash_secret(token))
            )
        ).scalar_one()
        assert link.used_at == NOW
    st = await _state()
    assert st is not None
    assert st.update_offset == 2
    assert st.last_update_at == NOW
    assert st.bot_username == "ulbi_test_bot"
    assert st.bot_checked_at == NOW
    methods = api.methods()
    assert {"deleteWebhook", "getMe", "getUpdates"} <= set(methods)
    # The reply goes out only after the batch was applied.
    assert methods.index("getUpdates") < methods.index("sendMessage")
    assert api.bodies("deleteWebhook") == [{"drop_pending_updates": False}]
    (poll,) = api.bodies("getUpdates")
    assert "offset" not in poll
    assert poll["timeout"] == tg_worker.POLL_TIMEOUT
    assert poll["allowed_updates"] == ["message", "my_chat_member"]
    (reply,) = api.sent_to(CHAT)
    assert reply["text"] == (
        "Connected to Ulbi Tracker as Member. You'll get a message when work needs you. "
        "Send /stop to disconnect."
    )
    assert "parse_mode" not in reply
    assert reply["link_preview_options"] == {"is_disabled": True}
    assert json.loads(heartbeat.read_text(encoding="utf-8"))["last_tick_ok"] is True

    # The next tick confirms the batch and binds or replies nothing twice.
    calls_before = len(api.calls)
    again = await _tick(api, now=NOW.replace(second=5))
    assert again.ok is True
    new_calls = api.calls[calls_before:]
    assert [m for m, _ in new_calls] == ["getUpdates"]
    assert new_calls[0][1]["offset"] == 2
    assert len(api.sent_to(CHAT)) == 1
    async with SessionLocal() as db:
        user = await db.get(User, member.id)
        assert user.telegram_linked_at == NOW


EXPIRED = "This link has expired. Open Settings → Telegram in the tracker and press Connect again."


async def _spend(token: str, *, chat: int, update_id: int = 1) -> None:
    """Bind `chat` with `token` through one tick of a fresh fake API."""
    api = FakeBotApi()
    api.updates = [private_text(update_id, chat, "/start " + token)]
    assert (await _tick(api)).ok is True


@pytest.mark.parametrize("case", ["used", "superseded", "expired", "unknown", "foreign_sender"])
async def test_a_dead_token_or_a_foreign_sender_binds_nothing(member, bob, heartbeat, case):
    token = await _token_for(member)
    from_id = None
    if case == "used":
        await _spend(token, chat=555)
        async with SessionLocal() as db:  # unbind again, so only the token's state decides
            u = await db.get(User, member.id)
            u.telegram_chat_id = None
            u.telegram_linked_at = None
            await db.commit()
    elif case == "superseded":
        await _token_for(member)
    elif case == "expired":
        token = await _token_for(member, now=NOW - telegram_service.LINK_TTL)
    elif case == "unknown":
        token = "x" * 32
    else:
        from_id = 9999  # a private chat whose sender is someone else (A18)
    api = FakeBotApi()
    api.updates = [private_text(10, CHAT, "/start " + token, from_id=from_id)]

    assert (await _tick(api)).ok is True

    async with SessionLocal() as db:
        bound = (
            (await db.execute(select(User).where(User.telegram_chat_id.is_not(None))))
            .scalars()
            .all()
        )
        assert bound == []
    assert [b["text"] for b in api.sent_to(CHAT)] == [EXPIRED]
    st = await _state()
    assert st is not None and st.update_offset == 11


async def test_one_chat_is_bound_to_one_account(member, bob, heartbeat):
    await _spend(await _token_for(member), chat=CHAT)
    await _spend(await _token_for(bob), chat=CHAT, update_id=2)

    async with SessionLocal() as db:
        old = await db.get(User, member.id)
        new = await db.get(User, bob.id)
        assert old.telegram_chat_id is None and old.telegram_linked_at is None
        assert new.telegram_chat_id == CHAT


async def test_unknown_text_and_unparsable_updates_still_move_the_offset(member, heartbeat):
    api = FakeBotApi()
    api.updates = [
        private_text(40, CHAT, "hello"),
        {"update_id": 41, "message": {"chat": "not a chat"}},
        {"update_id": 42, "edited_message": {}},
    ]
    assert (await _tick(api)).ok is True
    st = await _state()
    assert st is not None and st.update_offset == 43
    assert api.bodies("sendMessage") == []
