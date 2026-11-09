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

import httpx
import pytest
from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import hash_secret
from src.models import TelegramLinkToken, TelegramState, User
from src.services import telegram_service
from src.worker import loop
from src.worker import telegram as tg_worker

from .telegram_helpers import FAKE_TOKEN, FakeBotApi, err, private_kicked, private_text, tg_client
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
    # Only the free text gets an answer (the help reply); the broken updates get none.
    assert [b["text"] for b in api.bodies("sendMessage")] == [HELP]


# ── /stop, blocking the bot, help (D-15, A14) ────────────────────────────────

HELP = (
    "This bot sends Ulbi Tracker notifications. To connect, open Settings → Telegram in the "
    "tracker and press Connect Telegram. Send /stop to disconnect."
)
STOPPED = "Disconnected. You can connect again from Settings."


def _private_member_again(update_id: int, chat_id: int) -> dict:
    """The user of the private chat `chat_id` unblocked the bot."""
    update = private_kicked(update_id, chat_id)
    update["my_chat_member"]["old_chat_member"]["status"] = "kicked"
    update["my_chat_member"]["new_chat_member"] = {
        "status": "member",
        "user": update["my_chat_member"]["new_chat_member"]["user"],
    }
    return update


async def _bound(user_id: int) -> User:
    async with SessionLocal() as db:
        return await db.get(User, user_id)


@pytest.mark.parametrize("command", ["/stop", "/stop@ulbi_test_bot", "  /stop  "])
async def test_stop_unlinks_the_chat_and_replies(member, heartbeat, command):
    await _spend(await _token_for(member), chat=CHAT)
    async with SessionLocal() as db:
        u = await db.get(User, member.id)
        u.telegram_handle = "ivan_p"
        u.telegram_notify = False
        await db.commit()
    api = FakeBotApi()
    api.updates = [private_text(5, CHAT, command)]

    assert (await _tick(api)).ok is True

    user = await _bound(member.id)
    assert user.telegram_chat_id is None
    assert user.telegram_username is None
    assert user.telegram_linked_at is None
    assert user.telegram_handle == "ivan_p"  # the profile handle is kept
    assert user.telegram_notify is False  # and so is the DM switch
    assert [b["text"] for b in api.sent_to(CHAT)] == [STOPPED]


async def test_stop_from_an_unbound_chat_only_replies(member, heartbeat):
    await _spend(await _token_for(member), chat=CHAT)
    api = FakeBotApi()
    api.updates = [private_text(5, 4242, "/stop")]

    assert (await _tick(api)).ok is True

    assert (await _bound(member.id)).telegram_chat_id == CHAT
    assert [b["text"] for b in api.sent_to(4242)] == [STOPPED]


async def test_blocking_the_bot_unlinks_without_a_reply(member, heartbeat):
    await _spend(await _token_for(member), chat=CHAT)
    api = FakeBotApi()
    api.updates = [private_kicked(5, CHAT)]

    assert (await _tick(api)).ok is True

    assert (await _bound(member.id)).telegram_chat_id is None
    assert api.bodies("sendMessage") == []

    # Unblocking does not relink: only a new /start token does.
    api.updates = [_private_member_again(6, CHAT)]
    assert (await _tick(api, now=NOW.replace(second=5))).ok is True
    assert (await _bound(member.id)).telegram_chat_id is None
    assert api.bodies("sendMessage") == []
    st = await _state()
    assert st is not None and st.update_offset == 7


@pytest.mark.parametrize(
    "text", ["/help", "/start", "/help@ulbi_test_bot", "<b>hi</b> & <a href='x'>/stop now</a>"]
)
async def test_help_reply_never_echoes_the_input(member, heartbeat, text):
    api = FakeBotApi()
    api.updates = [private_text(5, CHAT, text)]

    assert (await _tick(api)).ok is True

    (reply,) = api.sent_to(CHAT)
    assert reply["text"] == HELP
    assert "parse_mode" not in reply
    if text not in ("/help", "/start", "/help@ulbi_test_bot"):
        assert text not in reply["text"]
        assert "<b>" not in reply["text"] and "href" not in reply["text"]
    assert (await _bound(member.id)).telegram_chat_id is None


async def test_one_reply_per_chat_per_batch(heartbeat):
    api = FakeBotApi()
    api.updates = [private_text(i, CHAT, f"spam {i}") for i in (5, 6, 7)]

    assert (await _tick(api)).ok is True

    assert len(api.sent_to(CHAT)) == 1
    st = await _state()
    assert st is not None and st.update_offset == 8


async def test_at_most_five_replies_per_tick(heartbeat):
    api = FakeBotApi()
    api.updates = [private_text(10 + i, 1000 + i, "hello") for i in range(8)]

    assert (await _tick(api)).ok is True

    assert len(api.bodies("sendMessage")) == tg_worker.MAX_REPLIES_PER_TICK == 5
    st = await _state()
    assert st is not None and st.update_offset == 18


# ── isolation (TG-04, D-13, D-26, D-27) ──────────────────────────────────────


async def test_tick_without_a_client_makes_no_request(member, heartbeat, monkeypatch):
    attempts: list[str] = []

    async def no_network(self, request, *args, **kwargs):
        attempts.append(request.method)
        raise AssertionError("no HTTP request expected without a Telegram client")

    monkeypatch.setattr(httpx.AsyncClient, "send", no_network)

    result = await _tick(None)

    assert result.ok is True
    assert attempts == []
    assert json.loads(heartbeat.read_text(encoding="utf-8"))["last_tick_ok"] is True
    async with SessionLocal() as db:
        user = await db.get(User, member.id)
        assert user.telegram_chat_id is None


@pytest.mark.parametrize("failure", ["fail_all", "raise_all", "step_raises"])
async def test_a_failing_bot_api_never_fails_the_tick(
    member, heartbeat, monkeypatch, caplog: pytest.LogCaptureFixture, failure
):
    token = await _token_for(member)
    api = FakeBotApi()
    api.updates = [private_text(1, CHAT, "/start " + token)]
    if failure == "step_raises":

        async def boom(*args, **kwargs):
            # An exception whose text holds the token must never reach the log.
            raise RuntimeError(f"https://api.telegram.org/bot{FAKE_TOKEN}/getUpdates")

        monkeypatch.setattr(telegram_service, "apply_updates", boom)
    else:
        setattr(api, failure, True)

    # Everything at DEBUG, but the docs job's markdown parser and the DB driver (noise only).
    caplog.set_level("INFO", logger="markdown_it")
    caplog.set_level("INFO", logger="aiosqlite")
    with caplog.at_level("DEBUG"):
        result = await _tick(api)

    assert result.ok is True
    assert json.loads(heartbeat.read_text(encoding="utf-8"))["last_tick_ok"] is True
    assert "getUpdates" in api.methods()
    async with SessionLocal() as db:
        user = await db.get(User, member.id)
        assert user.telegram_chat_id is None
    failed = [r.getMessage() for r in caplog.records if "telegram poll failed" in r.getMessage()]
    if failure == "step_raises":
        assert failed == ["telegram poll failed: RuntimeError"]
    else:
        # The Bot API answered (500) or never answered (connect): a code, not an exception.
        assert failed == []
    assert all(r.exc_info is None for r in caplog.records)
    assert "Traceback" not in caplog.text
    assert FAKE_TOKEN not in caplog.text
    assert FAKE_TOKEN.split(":", 1)[1] not in caplog.text


async def test_a_rejected_token_clears_the_bot_username(heartbeat):
    async with SessionLocal() as db:
        await telegram_service.record_bot_identity(
            db, username="old_bot", can_read_all=False, now=NOW
        )
        await db.commit()
    api = FakeBotApi()
    api.answers["getMe"].append(err(401, "Unauthorized"))
    api.answers["getUpdates"].append(err(401, "Unauthorized"))

    later = NOW.replace(minute=1)
    result = await _tick(api, now=later)

    assert result.ok is True
    st = await _state()
    assert st is not None
    assert st.bot_username is None
    assert st.bot_checked_at == later
    assert json.loads(heartbeat.read_text(encoding="utf-8"))["last_tick_ok"] is True


async def test_client_repr_never_shows_the_token():
    client = tg_client(FakeBotApi())
    try:
        for shown in (repr(client), str(client), f"{client}", f"{client!r}"):
            assert shown == "TelegramClient()"
            assert FAKE_TOKEN not in shown
    finally:
        await client.aclose()
