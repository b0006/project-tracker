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
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import hash_secret
from src.integrations.telegram_cards import help_text
from src.models import TelegramLinkToken, TelegramState, User
from src.services import telegram_service
from src.worker import loop
from src.worker import telegram as tg_worker

from .telegram_helpers import (
    FAKE_TOKEN,
    FakeBotApi,
    group_member_status,
    group_text,
    migrate_service,
    tg_client,
)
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


# ── who may bind, and how (D-17, A3, A26, T-06-20) ───────────────────────────


async def _issue(user: User, *, now: datetime = NOW) -> str:
    """A `team_chat` token for `user`, issued as the REST route would."""
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        issued = await telegram_service.issue_link_token(db, user=u, purpose="team_chat", now=now)
        await db.commit()
    return issued.token


async def _send(*updates: dict, now: datetime = LATER) -> FakeBotApi:
    api = FakeBotApi()
    api.updates = list(updates)
    assert (await _tick(api, now=now)).ok is True
    return api


@pytest.mark.parametrize(
    "command", ["/bindchat@ulbi_test_bot", "/bindchat@Ulbi_Test_Bot", "/bindchat"]
)
async def test_bindchat_with_or_without_the_bot_name_binds(lead, telegram_on, command):
    await _link(lead, LEAD_CHAT)
    token = await _issue(lead)
    api = await _send(group_text(1, GROUP, LEAD_CHAT, f"{command} {token}", title=TITLE))
    row = await _team_state()
    assert row.team_chat_id == GROUP
    assert row.team_chat_title == TITLE
    assert row.team_bound_by == lead.id
    (reply,) = api.sent_to(GROUP)
    assert reply["text"] == BOUND_TEXT


async def test_a_command_for_another_bot_binds_nothing(lead, telegram_on):
    await _link(lead, LEAD_CHAT)
    token = await _issue(lead)
    api = await _send(group_text(1, GROUP, LEAD_CHAT, f"/bindchat@other_bot {token}"))
    assert (await _team_state()).team_chat_id is None
    assert api.sent_to(GROUP) == []
    # The token is still live: the lead's own bot command binds with it afterwards.
    api = await _send(group_text(2, GROUP, LEAD_CHAT, f"/bindchat@ulbi_test_bot {token}"))
    assert (await _team_state()).team_chat_id == GROUP


async def _demote(user: User) -> None:
    async with SessionLocal() as db:
        (await db.get(User, user.id)).role = "member"
        await db.commit()


async def _deactivate(user: User) -> None:
    async with SessionLocal() as db:
        (await db.get(User, user.id)).is_active = False
        await db.commit()


async def _unlink(user: User) -> None:
    async with SessionLocal() as db:
        (await db.get(User, user.id)).telegram_chat_id = None
        await db.commit()


# The reason code each refusal logs (deploy WR-07); None: not a bind attempt the log names.
_REFUSAL_REASON = {
    "demoted": "not_lead (supergroup)",
    "deactivated": "not_lead (supergroup)",
    "other_sender": "sender_mismatch (supergroup)",
    "lead_not_linked": "sender_mismatch (supergroup)",
    "expired": "dead_token (supergroup)",
    "used": "dead_token (supergroup)",
    "superseded": "dead_token (supergroup)",
    "private_chat": None,
    "channel": "not_a_group (channel)",
    "member_token": "not_lead (supergroup)",
    "anonymous_admin": "anonymous_sender (supergroup)",
    "sender_chat": "anonymous_sender (supergroup)",
}


@pytest.mark.parametrize("case", list(_REFUSAL_REASON))
async def test_every_failed_check_binds_nothing_and_says_nothing(
    lead, member, telegram_on, case, caplog
):
    await _link(lead, LEAD_CHAT)
    await _link(member, 901)
    token = await _issue(lead)
    sender, chat, chat_type, now = LEAD_CHAT, GROUP, "supergroup", LATER
    if case == "demoted":
        await _demote(lead)
    elif case == "deactivated":
        await _deactivate(lead)
    elif case == "other_sender":
        sender = 901  # a linked teammate types the lead's command
    elif case == "lead_not_linked":
        await _unlink(lead)
    elif case == "expired":
        now = NOW + telegram_service.LINK_TTL
    elif case == "used":
        await _send(group_text(1, -100999, LEAD_CHAT, f"/bindchat {token}"))
        async with SessionLocal() as db:
            await telegram_service.unbind_team_chat(db, actor=await db.get(User, lead.id))
            await db.commit()
    elif case == "superseded":
        await _issue(lead)  # a newer token supersedes this one
    elif case == "private_chat":
        chat, chat_type = LEAD_CHAT, "private"
    elif case == "channel":
        chat_type = "channel"
    elif case == "member_token":
        token = await _issue(member)
        sender = 901

    update = group_text(5, chat, sender, f"/bindchat@ulbi_test_bot {token}", chat_type=chat_type)
    if case == "anonymous_admin":
        # core IN-07: a lead posting as an anonymous admin: `from` is GroupAnonymousBot.
        update["message"]["from"] = {
            "id": 1087968824,
            "is_bot": True,
            "first_name": "Group",
            "username": "GroupAnonymousBot",
        }
        update["message"]["sender_chat"] = {"id": chat, "type": "supergroup", "title": "Team"}
    elif case == "sender_chat":
        # A message sent on behalf of a chat that still names the lead's id in `from`.
        update["message"]["sender_chat"] = {"id": -100777, "type": "channel", "title": "News"}
    with caplog.at_level(logging.INFO, logger="tracker.telegram"):
        api = await _send(update, now=now)
    row = await _team_state()
    assert row.team_chat_id is None
    assert row.team_bound_by is None
    refusals = [
        r.getMessage() for r in caplog.records if "team-chat bind refused" in r.getMessage()
    ]
    reason = _REFUSAL_REASON[case]
    assert refusals == ([] if reason is None else [f"telegram: team-chat bind refused: {reason}"])
    for line in refusals:  # never an id or the token
        assert token not in line and str(chat) not in line and str(sender) not in line
    if case != "private_chat":
        assert api.bodies("sendMessage") == []  # no oracle in the group
    else:
        # A private chat never binds a team chat. D-20 (Phase 10, a deliberate change): the lead's
        # chat is linked, so it now gets the private command list instead of the connect help.
        assert [b["text"] for b in api.sent_to(LEAD_CHAT)] == [
            help_text("private", "ulbi_test_bot")
        ]


# ── topics (A4, A24) ─────────────────────────────────────────────────────────


async def test_a_bind_in_a_forum_topic_posts_into_that_topic(client, lead, login, telegram_on):
    await _link(lead, LEAD_CHAT)
    token = await _issue(lead)
    api = await _send(
        group_text(
            1, GROUP, LEAD_CHAT, f"/bindchat@ulbi_test_bot {token}", thread_id=55, is_topic=True
        )
    )
    row = await _team_state()
    assert row.team_thread_id == 55
    (reply,) = api.sent_to(GROUP)
    assert reply["message_thread_id"] == 55
    with _travel(LATER):
        auth = await login(client, lead.username)
        body = (await client.get(TEAM_CHAT, headers=auth)).json()
    assert body["thread"] is True
    assert "55" not in str(body)


async def test_a_reply_thread_is_not_a_topic(lead, telegram_on):
    await _link(lead, LEAD_CHAT)
    token = await _issue(lead)
    api = await _send(
        group_text(1, GROUP, LEAD_CHAT, f"/bindchat@ulbi_test_bot {token}", thread_id=77)
    )
    row = await _team_state()
    assert row.team_chat_id == GROUP
    assert row.team_thread_id is None
    (reply,) = api.sent_to(GROUP)
    assert "message_thread_id" not in reply


# ── rebinding, migration, removal (D-12, D-19, Pitfall 15) ───────────────────


async def test_rebinding_replaces_the_chat_and_the_old_token_is_spent(lead, mk_user, telegram_on):
    other_lead = await mk_user("lead2", "Second Lead", role="lead")
    await _link(lead, LEAD_CHAT)
    await _link(other_lead, 902)
    first = await _issue(lead)
    await _send(group_text(1, GROUP, LEAD_CHAT, f"/bindchat {first}", title="Old"))
    second = await _issue(other_lead)
    api = await _send(group_text(2, -100456, 902, f"/bindchat {second}", title="New"))
    row = await _team_state()
    assert (row.team_chat_id, row.team_chat_title, row.team_bound_by) == (
        -100456,
        "New",
        other_lead.id,
    )
    assert api.sent_to(-100456)[0]["text"] == BOUND_TEXT

    # The first token was spent: it cannot move the binding back.
    api = await _send(group_text(3, GROUP, LEAD_CHAT, f"/bindchat {first}", title="Old"))
    assert (await _team_state()).team_chat_id == -100456
    assert api.bodies("sendMessage") == []


async def test_a_supergroup_upgrade_moves_the_binding(lead, telegram_on):
    await _link(lead, LEAD_CHAT)
    token = await _issue(lead)
    await _send(
        group_text(1, -555, LEAD_CHAT, f"/bindchat {token}", chat_type="group", title=TITLE)
    )
    assert (await _team_state()).team_chat_id == -555

    # A service message from some other chat changes nothing.
    await _send(migrate_service(2, -777, -1007770000000))
    assert (await _team_state()).team_chat_id == -555

    api = await _send(migrate_service(3, -555, -1005550000000))
    row = await _team_state()
    assert row.team_chat_id == -1005550000000
    assert row.team_chat_title == TITLE
    assert row.team_last_error is None
    assert api.bodies("sendMessage") == []


@pytest.mark.parametrize("status", ["left", "kicked"])
async def test_removing_the_bot_marks_the_binding_broken(client, lead, login, telegram_on, status):
    await _link(lead, LEAD_CHAT)
    token = await _issue(lead)
    await _send(group_text(1, GROUP, LEAD_CHAT, f"/bindchat {token}", title=TITLE))

    # The bot leaving another chat changes nothing.
    await _send(group_member_status(2, -100999, status))
    assert (await _team_state()).team_last_error is None

    api = await _send(group_member_status(3, GROUP, status))
    row = await _team_state()
    assert row.team_chat_id == GROUP  # kept, so the lead sees why posting stopped
    assert row.team_last_error == "bot_removed"
    assert api.bodies("sendMessage") == []
    with _travel(LATER):
        auth = await login(client, lead.username)
        body = (await client.get(TEAM_CHAT, headers=auth)).json()
    assert body["bound"] is True
    assert body["broken"] is True
    assert body["last_error"] == "bot_removed"

    # A new bind clears the broken marker.
    fresh = await _issue(lead, now=LATER)
    await _send(group_text(4, GROUP, LEAD_CHAT, f"/bindchat {fresh}", title=TITLE), now=LATER)
    row = await _team_state()
    assert row.team_last_error is None
    with _travel(LATER):
        assert (await client.get(TEAM_CHAT, headers=auth)).json()["broken"] is False


# ── REST: disconnect, supersede, caps, Telegram off (D-19, D-24) ─────────────


async def test_disconnect_clears_the_binding_and_is_idempotent(client, lead, login, telegram_on):
    await _link(lead, LEAD_CHAT)
    token = await _issue(lead)
    await _send(group_text(1, GROUP, LEAD_CHAT, f"/bindchat {token}", thread_id=55, is_topic=True))
    with _travel(LATER):
        auth = await login(client, lead.username)
        first = await client.delete(TEAM_CHAT, headers=auth)
        assert first.status_code == 204, first.text
        body = (await client.get(TEAM_CHAT, headers=auth)).json()
        second = await client.delete(TEAM_CHAT, headers=auth)
    assert second.status_code == 204, second.text
    assert body == {
        "enabled": True,
        "bound": False,
        "chat_title": None,
        "thread": False,
        "bound_by": None,
        "bound_at": None,
        "broken": False,
        "last_error": None,
    }
    row = await _team_state()
    assert (row.team_chat_id, row.team_thread_id, row.team_bound_by) == (None, None, None)


async def _team_tokens(user_id: int) -> list[TelegramLinkToken]:
    async with SessionLocal() as db:
        return list(
            (
                await db.execute(
                    select(TelegramLinkToken)
                    .where(
                        TelegramLinkToken.user_id == user_id,
                        TelegramLinkToken.purpose == "team_chat",
                    )
                    .order_by(TelegramLinkToken.id)
                )
            )
            .scalars()
            .all()
        )


async def test_a_new_token_supersedes_the_old_one_and_the_eleventh_is_capped(
    client, lead, login, telegram_on
):
    await _link(lead, LEAD_CHAT)
    with _travel(NOW):
        auth = await login(client, lead.username)
        first = (await client.post(TEAM_TOKEN, headers=auth)).json()
        second = (await client.post(TEAM_TOKEN, headers=auth)).json()
    old, new = _token_of(first["startgroup_url"]), _token_of(second["startgroup_url"])
    assert old != new
    rows = await _team_tokens(lead.id)
    assert [r.token_hash for r in rows] == [hash_secret(old), hash_secret(new)]
    assert rows[0].superseded_at == NOW and rows[1].superseded_at is None

    api = await _send(group_text(1, GROUP, LEAD_CHAT, f"/start@ulbi_test_bot {old}"))
    assert (await _team_state()).team_chat_id is None
    assert api.bodies("sendMessage") == []

    with _travel(NOW):
        for _ in range(telegram_service.LINK_TOKENS_PER_HOUR - 2):
            ok = await client.post(TEAM_TOKEN, headers=auth)
            assert ok.status_code == 200, ok.text
        capped = await client.post(TEAM_TOKEN, headers=auth)
    assert capped.status_code == 429, capped.text
    assert capped.json()["code"] == "rate_limited"
    assert len(await _team_tokens(lead.id)) == telegram_service.LINK_TOKENS_PER_HOUR


@pytest.mark.parametrize("username", [None, "ulbi_test_bot"])
async def test_without_telegram_the_token_is_unavailable(
    client, lead, login, monkeypatch, username
):
    if username is None:
        monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)  # on, but no name yet
    else:
        monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")  # off
        async with SessionLocal() as db:
            await telegram_service.record_bot_identity(
                db, username=username, can_read_all=False, now=NOW
            )
            await db.commit()
    with _travel(NOW):
        auth = await login(client, lead.username)
        r = await client.post(TEAM_TOKEN, headers=auth)
        status = (await client.get(TEAM_CHAT, headers=auth)).json()
    assert r.status_code == 503, r.text
    assert r.json()["code"] == "telegram_unavailable"
    assert status["enabled"] is (username is None)
    assert await _team_tokens(lead.id) == []


# ── privacy (D-18, T-06-22) ──────────────────────────────────────────────────


async def test_other_group_text_is_neither_stored_nor_logged(lead, telegram_on, caplog):
    await _link(lead, LEAD_CHAT)
    secret = "quarterly-salaries-are-in-the-sheet"
    caplog.set_level(logging.DEBUG)
    for name in ("markdown_it", "aiosqlite"):
        logging.getLogger(name).setLevel(logging.INFO)
    api = await _send(
        group_text(1, GROUP, LEAD_CHAT, secret),
        group_text(2, GROUP, LEAD_CHAT, f"/bindchat {secret}-not-a-token-x"),
        group_text(3, GROUP, LEAD_CHAT, f"/start@ulbi_test_bot {secret}"),
    )
    assert api.bodies("sendMessage") == []
    assert secret not in caplog.text
    row = await _team_state()
    assert row.team_chat_id is None
    async with SessionLocal() as db:
        for table in ("telegram_state", "telegram_link_tokens", "outbound_telegram", "users"):
            dump = (await db.execute(text(f"SELECT * FROM {table}"))).all()
            assert secret not in repr(dump), table
