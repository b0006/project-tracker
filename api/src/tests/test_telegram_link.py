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
from src.services import telegram_service, user_service
from src.services.authz import SYSTEM
from src.worker import loop
from src.worker import telegram as tg_worker

from .telegram_helpers import FAKE_TOKEN, FakeBotApi, group_text, private_text, tg_client
from .test_reports import _travel

NOW = datetime(2026, 11, 11, 9, tzinfo=UTC)  # a Wednesday: no Friday job in the tick
CHAT = 777
ME = "/api/v1/telegram/me"
LINK = "/api/v1/telegram/link"
NOTIFY = "/api/v1/telegram/notify"
EN_DASH = chr(0x2013)  # the quiet-hours label joins the hours with an en dash


@pytest.fixture(autouse=True)
def _fresh_process_state(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test is a fresh worker process: the webhook not cleared yet, getMe not run yet, and
    the heartbeat in a temp dir."""
    monkeypatch.setattr(tg_worker, "_webhook_cleared", False)
    monkeypatch.setattr(tg_worker, "_getme_at", None)
    monkeypatch.setattr(tg_worker, "_conflict_warned_at", None)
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


# ── unlink, the DM switch, the hints (D-01, D-24, A19) ───────────────────────


async def _bind(user: User, *, chat: int = CHAT, username: str | None = "ivan_tg") -> None:
    """Bind `user` to `chat` as the worker would after a valid `/start`."""
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.telegram_chat_id = chat
        u.telegram_username = username
        u.telegram_linked_at = NOW
        u.telegram_notify = True
        await db.commit()


async def _set_handle(user: User, handle: str | None) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.telegram_handle = handle
        await db.commit()


async def test_delete_link_unlinks_and_keeps_the_handle(client, member, login, telegram_on):
    await _bind(member)
    await _set_handle(member, "ivan_p")
    with _travel(NOW):
        auth = await login(client, member.username)
        first = await client.delete(LINK, headers=auth)
        assert first.status_code == 204, first.text
        async with SessionLocal() as db:
            user = await db.get(User, member.id)
            assert user.telegram_chat_id is None
            assert user.telegram_username is None
            assert user.telegram_linked_at is None
            assert user.telegram_handle == "ivan_p"
        # Idempotent: unlinking again is 204 too.
        second = await client.delete(LINK, headers=auth)
        assert second.status_code == 204, second.text
        me = (await client.get(ME, headers=auth)).json()
    assert me["linked"] is False
    assert me["telegram_handle"] == "ivan_p"


async def test_notify_switch_turns_dms_off_and_on(client, member, login, telegram_on):
    await _bind(member)
    with _travel(NOW):
        auth = await login(client, member.username)
        off = await client.put(NOTIFY, json={"enabled": False}, headers=auth)
        assert off.status_code == 200, off.text
        assert off.json()["notify"] is False
        assert off.json()["linked"] is True
        async with SessionLocal() as db:
            assert (await db.get(User, member.id)).telegram_notify is False
        on = await client.put(NOTIFY, json={"enabled": True}, headers=auth)
        assert on.status_code == 200, on.text
        assert on.json()["notify"] is True
        bad = await client.put(NOTIFY, json={}, headers=auth)
        assert bad.status_code == 422, bad.text


@pytest.mark.parametrize(
    ("handle", "tg_username", "linked", "expected"),
    [
        ("Ivan_P", "ivan_q", True, True),
        ("ivan_p", "IVAN_P", True, False),
        ("Ivan_P", "ivan_q", False, False),
        (None, "ivan_q", True, False),
        ("ivan_p", None, True, False),
    ],
)
async def test_handle_mismatch_is_a_hint_only(
    client, member, login, telegram_on, handle, tg_username, linked, expected
):
    await _set_handle(member, handle)
    if linked:
        await _bind(member, username=tg_username)
    with _travel(NOW):
        auth = await login(client, member.username)
        me = (await client.get(ME, headers=auth)).json()
    assert me["handle_mismatch"] is expected
    # Nothing is rewritten: the handle and the Telegram username stay as they were.
    assert me["telegram_handle"] == handle
    async with SessionLocal() as db:
        user = await db.get(User, member.id)
        assert user.telegram_handle == handle


async def test_quiet_hours_come_from_the_settings(client, member, login, telegram_on, monkeypatch):
    with _travel(NOW):
        auth = await login(client, member.username)
        default = (await client.get(ME, headers=auth)).json()["quiet_hours"]
        monkeypatch.setattr(settings, "TEAM_TZ", "America/New_York")
        monkeypatch.setattr(settings, "TELEGRAM_QUIET_HOURS", "7-9")
        other = (await client.get(ME, headers=auth)).json()["quiet_hours"]
        monkeypatch.setattr(settings, "TELEGRAM_QUIET_HOURS", "")
        off = (await client.get(ME, headers=auth)).json()["quiet_hours"]
    assert default == {
        "start": "22:00",
        "end": "09:00",
        "tz": "Europe/Moscow",
        "label": f"22:00{EN_DASH}09:00 Moscow time",
    }
    assert other == {
        "start": "07:00",
        "end": "09:00",
        "tz": "America/New_York",
        "label": f"07:00{EN_DASH}09:00 New York time",
    }
    assert off is None


# ── deactivation (A21) ───────────────────────────────────────────────────────


async def test_deactivation_supersedes_both_kinds_of_token(
    client, lead, member, login, telegram_on
):
    async with SessionLocal() as db:
        u = await db.get(User, member.id)
        user_link = await telegram_service.issue_link_token(
            db, user=u, purpose="user_link", now=NOW
        )
        await telegram_service.issue_link_token(db, user=u, purpose="team_chat", now=NOW)
        await db.commit()
    with _travel(NOW):
        lead_auth = await login(client, lead.username)
        off = await client.delete(f"/api/v1/users/{member.id}", headers=lead_auth)
        assert off.status_code in (200, 204), off.text
        back = await client.post(f"/api/v1/users/{member.id}/reactivate", headers=lead_auth)
        assert back.status_code == 200, back.text

    rows = await _link_rows(member.id)
    assert {r.purpose for r in rows} == {"user_link", "team_chat"}
    assert all(r.superseded_at == NOW for r in rows)

    # After the reactivation the old token binds nothing.
    api = FakeBotApi()
    api.updates = [private_text(1, CHAT, "/start " + user_link.token)]
    assert (await _tick(api, now=NOW + timedelta(minutes=1))).ok is True
    async with SessionLocal() as db:
        assert (await db.get(User, member.id)).telegram_chat_id is None
    (reply,) = api.sent_to(CHAT)
    assert reply["text"].startswith("This link has expired.")


# ── 503 and the hourly cap at their edges (D-16, D-24..D-26, T-06-07) ────────


async def test_without_a_bot_token_telegram_is_off(client, member, login, monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")
    await _seed_bot_username()  # a name cached earlier changes nothing
    with _travel(NOW):
        auth = await login(client, member.username)
        me = await client.get(ME, headers=auth)
        r = await client.post(LINK, headers=auth)
    assert me.status_code == 200, me.text
    assert me.json()["enabled"] is False
    assert r.status_code == 503, r.text
    assert r.json()["code"] == "telegram_unavailable"
    assert await _link_rows(member.id) == []


async def test_a_token_without_a_cached_bot_name_is_unavailable(client, member, login, monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    await _seed_bot_username(None)
    with _travel(NOW):
        auth = await login(client, member.username)
        me = (await client.get(ME, headers=auth)).json()
        r = await client.post(LINK, headers=auth)
    assert me["enabled"] is True
    assert me["bot_username"] is None
    assert r.status_code == 503, r.text
    assert r.json()["code"] == "telegram_unavailable"
    assert await _link_rows(member.id) == []


async def test_the_eleventh_link_in_an_hour_is_rate_limited(client, member, login, telegram_on):
    with _travel(NOW):
        auth = await login(client, member.username)
        for _ in range(telegram_service.LINK_TOKENS_PER_HOUR):
            ok = await client.post(LINK, headers=auth)
            assert ok.status_code == 200, ok.text
        capped = await client.post(LINK, headers=auth)
    assert capped.status_code == 429, capped.text
    assert capped.json()["code"] == "rate_limited"
    rows = await _link_rows(member.id)
    assert len(rows) == telegram_service.LINK_TOKENS_PER_HOUR  # the refusal stored nothing
    # Each link superseded the one before: only the newest is live.
    assert [r.superseded_at is None for r in rows] == [False] * 9 + [True]

    # A second before the hour is up the old links still count; once they are an hour old they
    # no longer do (the window is the last hour, exclusive).
    with _travel(NOW + timedelta(minutes=59, seconds=59)):
        still = await client.post(LINK, headers=auth)
    assert still.status_code == 429, still.text
    with _travel(NOW + timedelta(hours=1)):
        again = await client.post(LINK, headers=auth)
    assert again.status_code == 200, again.text
    assert len(await _link_rows(member.id)) == telegram_service.LINK_TOKENS_PER_HOUR + 1


# ── a lead's password reset and Disconnect end every Telegram path (core HI-01, IN-04) ──


async def _issue(user: User, purpose: str) -> str:
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        issued = await telegram_service.issue_link_token(db, user=u, purpose=purpose, now=NOW)
        await db.commit()
    return issued.token


@pytest.mark.parametrize("target_role", ["member", "lead"])
async def test_a_lead_reset_unlinks_telegram_and_kills_the_unused_tokens(
    client, lead, mk_user, login, telegram_on, target_role
):
    target = await mk_user("target", "Target", role=target_role)
    await _bind(target)
    user_link = await _issue(target, "user_link")
    team_token = await _issue(target, "team_chat") if target_role == "lead" else None
    with _travel(NOW):
        lead_auth = await login(client, lead.username)
        r = await client.post(f"/api/v1/users/{target.id}/reset-password", headers=lead_auth)
        assert r.status_code == 200, r.text

    async with SessionLocal() as db:
        u = await db.get(User, target.id)
        assert u.telegram_chat_id is None
        assert u.telegram_username is None
    rows = await _link_rows(target.id)
    assert rows and all(r.superseded_at is not None for r in rows)

    # The pre-reset Connect link binds nothing, and the old chat can no longer bind the team chat
    # as this lead (a team-chat token issued before the reset is dead, and the chat is unlinked).
    api = FakeBotApi()
    api.updates = [private_text(1, CHAT, "/start " + user_link)]
    if team_token is not None:
        api.updates.append(group_text(2, -100500, CHAT, f"/bindchat {team_token}"))
    assert (await _tick(api, now=NOW + timedelta(minutes=1))).ok is True
    async with SessionLocal() as db:
        assert (await db.get(User, target.id)).telegram_chat_id is None
        state = await telegram_service.state(db)
        assert state.team_chat_id is None
    (reply,) = api.sent_to(CHAT)
    assert reply["text"].startswith("This link has expired.")


async def test_a_lead_reset_from_the_cli_unlinks_telegram_too(member, telegram_on):
    await _bind(member)
    token = await _issue(member, "user_link")
    async with SessionLocal() as db:
        await user_service.reset_password(db, actor=SYSTEM, user_id=member.id)
        await db.commit()
    async with SessionLocal() as db:
        assert (await db.get(User, member.id)).telegram_chat_id is None
    (row,) = [r for r in await _link_rows(member.id) if r.token_hash == hash_secret(token)]
    assert row.superseded_at is not None


async def test_disconnect_also_kills_an_unused_connect_link(client, member, login, telegram_on):
    with _travel(NOW):
        auth = await login(client, member.username)
        token = _token_of((await client.post(LINK, headers=auth)).json()["url"])
        assert (await client.delete(LINK, headers=auth)).status_code == 204
    (row,) = await _link_rows(member.id)
    assert row.superseded_at is not None

    api = FakeBotApi()
    api.updates = [private_text(1, CHAT, "/start " + token)]
    assert (await _tick(api, now=NOW + timedelta(minutes=1))).ok is True
    async with SessionLocal() as db:
        assert (await db.get(User, member.id)).telegram_chat_id is None
    (reply,) = api.sent_to(CHAT)
    assert reply["text"].startswith("This link has expired.")
