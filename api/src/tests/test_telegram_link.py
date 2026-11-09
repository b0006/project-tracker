"""Linking Telegram over REST (Phase 6, TG-01; D-01, D-02, D-16, D-24..D-26, A19, A21).

A signed-in user gets a one-time `t.me` deep link from the API, presses Start in Telegram (the
worker's poll binds the chat), and sees the link as active; they can unlink and mute from the
tracker. The API never calls Telegram: every test here enables Telegram by setting the bot token
to `FAKE_TOKEN` and seeding the cached bot username, and every worker tick runs on the fake Bot
API (`telegram_helpers`, `httpx.MockTransport`). No test reaches the network.

REST calls run inside `_travel(...)` (a frozen clock), and each test signs in inside it, so the
JWT and the token lifetimes use the same pinned time.
"""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import hash_secret
from src.models import TelegramLinkToken, User
from src.services import telegram_service
from src.worker import loop
from src.worker import telegram as tg_worker

from .telegram_helpers import FAKE_TOKEN, FakeBotApi, private_text, tg_client
from .test_reports import _travel

NOW = datetime(2026, 11, 11, 9, tzinfo=UTC)  # a Wednesday: no Friday job in the tick
CHAT = 777
ME = "/api/v1/telegram/me"
LINK = "/api/v1/telegram/link"
NOTIFY = "/api/v1/telegram/notify"


@pytest.fixture(autouse=True)
def _fresh_process_state(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test is a fresh worker process: the webhook not cleared yet, getMe not run yet, and
    the heartbeat in a temp dir."""
    monkeypatch.setattr(tg_worker, "_webhook_cleared", False)
    monkeypatch.setattr(tg_worker, "_getme_at", None)
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))


async def _seed_bot_username(username: str | None = "ulbi_test_bot") -> None:
    async with SessionLocal() as db:
        await telegram_service.record_bot_identity(
            db, username=username, can_read_all=False, now=NOW
        )
        await db.commit()


@pytest.fixture
async def telegram_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Telegram is on: a bot token is set and the worker cached the bot's username."""
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    await _seed_bot_username()


async def _tick(api: FakeBotApi, *, now: datetime) -> loop.TickResult:
    client = tg_client(api)
    try:
        with _travel(now):
            return await loop.tick(
                now=now, session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
            )
    finally:
        await client.aclose()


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


def _token_of(url: str) -> str:
    prefix = "https://t.me/ulbi_test_bot?start="
    assert url.startswith(prefix), url
    return url[len(prefix) :]


async def _link_rows(user_id: int) -> list[TelegramLinkToken]:
    async with SessionLocal() as db:
        return list(
            (
                await db.execute(
                    select(TelegramLinkToken)
                    .where(TelegramLinkToken.user_id == user_id)
                    .order_by(TelegramLinkToken.id)
                )
            )
            .scalars()
            .all()
        )


async def test_tracer_link_then_start_then_me_shows_linked(
    client: AsyncClient, member, login, telegram_on
):
    with _travel(NOW):
        auth = await login(client, member.username)
        before = await client.get(ME, headers=auth)
        assert before.status_code == 200, before.text
        assert before.json()["enabled"] is True
        assert before.json()["bot_username"] == "ulbi_test_bot"
        assert before.json()["linked"] is False

        r = await client.post(LINK, headers=auth)
        assert r.status_code == 200, r.text
        body = r.json()
        token = _token_of(body["url"])
        assert re.fullmatch(r"[A-Za-z0-9_-]{32}", token), token
        assert datetime.fromisoformat(body["expires_at"]) == NOW + telegram_service.LINK_TTL

        # Only the token's sha256 is stored, never the token.
        (row,) = await _link_rows(member.id)
        assert row.token_hash == hash_secret(token)
        assert row.purpose == "user_link"
        assert token not in {row.token_hash, row.purpose}

        still = await client.get(ME, headers=auth)
        assert still.json()["linked"] is False

    api = FakeBotApi()
    api.updates = [private_text(1, CHAT, "/start " + token, username="ivan_tg")]
    later = NOW + timedelta(minutes=1)
    assert (await _tick(api, now=later)).ok is True

    with _travel(later):
        after = await client.get(ME, headers=auth)
    assert after.status_code == 200, after.text
    me = after.json()
    assert me["linked"] is True
    assert me["telegram_username"] == "ivan_tg"
    assert datetime.fromisoformat(me["linked_at"]) == later
    assert me["notify"] is True
    assert not any("chat_id" in key for key in _keys(me))
    assert str(CHAT) not in after.text
    async with SessionLocal() as db:
        user = await db.get(User, member.id)
        assert user.telegram_chat_id == CHAT

