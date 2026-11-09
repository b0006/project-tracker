"""The bot's long poll in the worker (Phase 6, TG-01, TG-04; D-13..D-16, D-27): a member's one-time
token sent as `/start TOKEN` binds their Telegram chat on the next tick, with the offset stored in
the same transaction and one reply after the commit; the step never hurts the tick.

Every Telegram client here runs on the fake Bot API (`telegram_helpers`, `httpx.MockTransport`):
no test reaches the network. Ticks are driven directly with a pinned clock (ADR 0013).
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import hash_secret
from src.integrations.telegram_client import TelegramClient
from src.models import TelegramLinkToken, TelegramState, User
from src.services import telegram_service
from src.worker import loop
from src.worker import telegram as tg_worker

from .telegram_helpers import (
    FAKE_TOKEN,
    UPDATE_DATE,
    FakeBotApi,
    err,
    private_kicked,
    private_text,
    tg_client,
)
from .test_reports import _travel

NOW = datetime(2026, 11, 11, 9, tzinfo=UTC)  # a Wednesday: no Friday job in the tick
CHAT = 777
SEEN = datetime.fromtimestamp(UPDATE_DATE, UTC)  # when Telegram created the built updates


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
    monkeypatch.setattr(tg_worker, "_conflict_warned_at", None)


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
    assert st.last_update_at == SEEN  # the update's own time (core IN-03)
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


async def test_slow_replies_stop_at_their_own_budget(heartbeat, monkeypatch):
    """core IN-05: replies share a small budget of their own, so a slow Telegram answering the
    poll's replies cannot use up the step's time and starve the fan-out and the sender."""
    monkeypatch.setattr(tg_worker, "REPLY_BUDGET_SECONDS", 0.15)
    api = FakeBotApi()
    api.updates = [private_text(10 + i, 1000 + i, "hello") for i in range(5)]

    async def slow(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/sendMessage"):
            await asyncio.sleep(0.1)
        return api(request)

    client = TelegramClient(
        FAKE_TOKEN, transport=httpx.MockTransport(slow), api_base="https://api.telegram.org"
    )
    try:
        with _travel(NOW):
            result = await loop.tick(
                now=NOW, session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
            )
    finally:
        await client.aclose()
    assert result.ok is True
    # The first reply fits; the second is cut at 0.15 s (before the fake records it) and the
    # rest are dropped.
    assert len(api.bodies("sendMessage")) == 1
    st = await _state()
    assert st is not None and st.update_offset == 15  # the batch itself was applied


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


# ── conflicts, silence and a revoked token (Pitfalls 6-7, A6, D-16) ──────────

CONFLICT = "telegram: getUpdates conflict (another poller or a webhook)"


def _conflict() -> httpx.Response:
    return err(409, "Conflict: terminated by other getUpdates request")


def _warnings(caplog: pytest.LogCaptureFixture, text: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.levelno == logging.WARNING and text in r.getMessage()]


async def test_a_conflict_changes_nothing_and_clears_the_webhook_again(
    member, heartbeat, caplog: pytest.LogCaptureFixture
):
    api = FakeBotApi()
    api.updates = [private_text(1, CHAT, "hello")]
    assert (await _tick(api)).ok is True  # offset 2, the webhook cleared
    token = await _token_for(member)
    api.updates = [private_text(2, CHAT, "/start " + token)]

    caplog.set_level("INFO", logger="markdown_it")
    caplog.set_level("INFO", logger="aiosqlite")
    with caplog.at_level("INFO"):
        api.answers["getUpdates"].append(_conflict())
        before = len(api.calls)
        assert (await _tick(api, now=NOW.replace(second=5))).ok is True
        second = [m for m, _ in api.calls[before:]]

        api.answers["getUpdates"].append(_conflict())
        before = len(api.calls)
        assert (await _tick(api, now=NOW.replace(second=10))).ok is True
        third = [m for m, _ in api.calls[before:]]

    # The 409 bound nothing and kept the offset.
    assert (await _bound(member.id)).telegram_chat_id is None
    st = await _state()
    assert st is not None and st.update_offset == 2
    # The webhook was cleared in the first tick; each tick after a 409 clears it again first.
    assert second == ["getUpdates"]
    assert third == ["deleteWebhook", "getUpdates"]
    # One WARNING for the two conflicts within the hour, never with the token.
    assert len(_warnings(caplog, CONFLICT)) == 1
    assert FAKE_TOKEN not in caplog.text

    # The next good tick clears the webhook again, then the /start binds.
    before = len(api.calls)
    assert (await _tick(api, now=NOW.replace(second=15))).ok is True
    assert [m for m, _ in api.calls[before:]][:2] == ["deleteWebhook", "getUpdates"]
    assert (await _bound(member.id)).telegram_chat_id == CHAT

    # An hour after the first WARNING, the next conflict warns again.
    caplog.clear()
    api.answers["getUpdates"].append(_conflict())
    with caplog.at_level("INFO"):
        assert (await _tick(api, now=NOW.replace(hour=10, second=6))).ok is True
    assert len(_warnings(caplog, CONFLICT)) == 1


@pytest.mark.parametrize(("idle", "sent"), [(timedelta(days=7), None), (timedelta(days=1), 50)])
async def test_offset_is_dropped_after_six_idle_days(heartbeat, idle, sent):
    async with SessionLocal() as db:
        row = await telegram_service.state(db)
        row.update_offset = 50
        row.last_update_at = NOW - idle
        await db.commit()
    api = FakeBotApi()

    assert (await _tick(api)).ok is True

    (poll,) = api.bodies("getUpdates")
    assert poll.get("offset") == sent
    if sent is None:
        assert "offset" not in poll
    st = await _state()
    assert st is not None and st.update_offset == 50  # no update came: nothing stored


async def test_offset_after_a_week_takes_the_new_ids(member, heartbeat):
    """After the idle reset, Telegram may restart update ids below the stored offset (F9): the
    new low id is processed and becomes the offset."""
    async with SessionLocal() as db:
        row = await telegram_service.state(db)
        row.update_offset = 900
        row.last_update_at = NOW - timedelta(days=8)
        await db.commit()
    token = await _token_for(member)
    api = FakeBotApi()
    api.updates = [private_text(12, CHAT, "/start " + token)]

    assert (await _tick(api)).ok is True

    assert (await _bound(member.id)).telegram_chat_id == CHAT
    st = await _state()
    assert st is not None and st.update_offset == 13
    assert st.last_update_at == SEEN  # the update's own time (core IN-03)


async def test_offset_moves_past_an_unknown_update_type(member, heartbeat):
    api = FakeBotApi()
    api.updates = [
        {
            "update_id": 41,
            "edited_message": {
                "message_id": 1,
                "date": 1_793_000_000,
                "chat": {"id": CHAT, "type": "private"},
                "text": "/stop",
            },
        }
    ]

    assert (await _tick(api)).ok is True

    st = await _state()
    assert st is not None and st.update_offset == 42
    assert api.bodies("sendMessage") == []
    async with SessionLocal() as db:
        bound = (await db.execute(select(User).where(User.telegram_chat_id.is_not(None)))).all()
        assert bound == []


async def test_getme_401_clears_the_name_until_a_later_refresh(
    client, member, login, heartbeat, monkeypatch
):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    clock = [1_000.0]
    monkeypatch.setattr(tg_worker, "_clock", lambda: clock[0])
    async with SessionLocal() as db:
        await telegram_service.record_bot_identity(
            db, username="ulbi_test_bot", can_read_all=False, now=NOW
        )
        await db.commit()
    api = FakeBotApi()
    api.answers["getMe"].append(err(401, "Unauthorized"))

    assert (await _tick(api)).ok is True
    st = await _state()
    assert st is not None and st.bot_username is None
    with _travel(NOW):
        auth = await login(client, member.username)
        refused = await client.post("/api/v1/telegram/link", headers=auth)
    assert refused.status_code == 503, refused.text
    assert refused.json()["code"] == "telegram_unavailable"

    # Within BOT_REFRESH no second getMe is sent.
    clock[0] += tg_worker.BOT_REFRESH.total_seconds() - 1
    assert (await _tick(api, now=NOW.replace(second=5))).ok is True
    assert api.methods().count("getMe") == 1

    # After BOT_REFRESH an ok getMe restores the name, and links work again.
    clock[0] += 1
    later = NOW.replace(second=10)
    assert (await _tick(api, now=later)).ok is True
    assert api.methods().count("getMe") == 2
    st = await _state()
    assert st is not None and st.bot_username == "ulbi_test_bot"
    assert st.bot_checked_at == later
    with _travel(later):
        r = await client.post("/api/v1/telegram/link", headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["url"].startswith("https://t.me/ulbi_test_bot?start=")


# ── one bad update, reply ranking, the update's own time (core WR-03, IN-01, IN-03) ──


async def test_an_update_whose_handling_raises_is_skipped_and_the_rest_still_bind(
    member, heartbeat, monkeypatch, caplog
):
    token = await _token_for(member)
    real = telegram_service._on_message

    async def flaky(db, msg, *, now):
        if msg.text == "poison":
            # A write before the failure must be rolled back with it (the savepoint).
            row = await telegram_service.state(db)
            row.bot_username = "changed_by_the_poison"
            await db.flush()
            raise RuntimeError("an unexpected shape")
        return await real(db, msg, now=now)

    monkeypatch.setattr(telegram_service, "_on_message", flaky)
    api = FakeBotApi()
    api.updates = [
        private_text(7, 4444, "poison"),
        private_text(8, CHAT, "/start " + token),
    ]
    with caplog.at_level(logging.WARNING, logger="tracker.telegram"):
        assert (await _tick(api)).ok is True

    assert (await _bound(member.id)).telegram_chat_id == CHAT
    st = await _state()
    assert st is not None and st.update_offset == 9  # past the poison too
    assert st.bot_username == "ulbi_test_bot"  # the poison's write was rolled back
    assert api.sent_to(4444) == []
    (line,) = [r.getMessage() for r in caplog.records if "skipped" in r.getMessage()]
    assert line == "telegram: update 7 skipped: RuntimeError"
    assert "poison" not in caplog.text and "unexpected shape" not in caplog.text


async def test_a_bind_confirmation_is_never_replaced_or_dropped_for_help_texts(member, heartbeat):
    token = await _token_for(member)
    api = FakeBotApi()
    strangers = [private_text(20 + i, 2000 + i, "hello") for i in range(6)]
    api.updates = [
        *strangers,
        private_text(30, CHAT, "/start " + token),
        private_text(31, CHAT, "thanks!"),  # help text after the bind in the same batch
    ]
    assert (await _tick(api)).ok is True

    (reply,) = api.sent_to(CHAT)
    assert reply["text"].startswith("Connected to Ulbi Tracker as Member.")
    assert len(api.bodies("sendMessage")) == tg_worker.MAX_REPLIES_PER_TICK


async def test_last_update_at_is_the_updates_own_time(heartbeat):
    api = FakeBotApi()
    old = private_text(40, CHAT, "hello")
    old["message"]["date"] = UPDATE_DATE - 20 * 3600  # read 20 h late (a worker outage)
    api.updates = [old]
    assert (await _tick(api)).ok is True
    st = await _state()
    assert st is not None
    assert st.last_update_at == datetime.fromtimestamp(UPDATE_DATE - 20 * 3600, UTC)
