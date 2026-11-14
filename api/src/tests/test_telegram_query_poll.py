"""The bot's query commands at the tick level (Phase 10, ADR 0028; BOTQ-01..03; D-01, D-02, D-05,
D-06, D-08, D-14, D-19, D-22).

In the bound, unbroken team chat `/t@bot UL-n` is answered in the same worker tick: the poll's
transaction records the intent, the worker computes the answer in its own committed session and
sends it after the poll's replies as a plain-text reply to the asking message, in its topic.

Every Telegram client runs on the fake Bot API (`telegram_helpers`): no test reaches Telegram.
"""

from __future__ import annotations

import logging

import pytest
from httpx import AsyncClient

from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.telegram_cards import help_text
from src.models import TelegramState, User
from src.services import telegram_query_service, telegram_service
from src.worker import telegram_queries

from .telegram_helpers import FakeBotApi, private_text
from .telegram_query_helpers import (
    TEAM_CHAT,
    ask,
    bind_team_chat,
    fresh_process_state,
    link,
    tick,
)

ASKER = 4242
BASE = "/api/v1"


@pytest.fixture(autouse=True)
def _fresh_process_state(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    fresh_process_state(monkeypatch, tmp_path)


async def _ticket(client: AsyncClient, auth: dict, title: str, **body) -> int:
    r = await client.post(
        f"{BASE}/tickets", json={"title": title, "area": "BACKEND", **body}, headers=auth
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _offset() -> int | None:
    async with SessionLocal() as db:
        row = await db.get(TelegramState, 1)
        return None if row is None else row.update_offset


def _link_of(key: str) -> str:
    return f"{settings.PUBLIC_UI_URL.rstrip('/')}/tickets/{key}"


@pytest.fixture
async def ticket_key(client: AsyncClient, lead: User, lead_auth: dict, member: User) -> str:
    ticket_id = await _ticket(
        client, lead_auth, "Login form", assignees=[member.id, lead.id], status="IN_PROGRESS"
    )
    return f"UL-{ticket_id}"


async def test_tracer_t_in_the_team_chat_answers_a_card_as_a_reply(ticket_key):
    await bind_team_chat()
    api = FakeBotApi()
    api.updates = [ask(31, f"/t@ulbi_test_bot {ticket_key}", from_id=ASKER)]

    result = await tick(api)

    assert result.ok is True
    (body,) = api.sent_to(TEAM_CHAT)
    text = body["text"]
    assert text.startswith(f"{ticket_key} · Login form\n")
    assert "\nIN_PROGRESS · BACKEND\n" in text
    assert "\nAssignees: Lead, Member\n" in text
    assert text.endswith(_link_of(ticket_key))
    assert body["reply_parameters"] == {"message_id": 31, "allow_sending_without_reply": True}
    assert body["link_preview_options"] == {"is_disabled": True}
    assert "parse_mode" not in body
    assert "message_thread_id" not in body
    methods = api.methods()
    assert methods.index("getUpdates") < methods.index("sendMessage")
    assert await _offset() == 32


async def test_a_forum_topic_question_is_answered_in_its_topic(ticket_key):
    await bind_team_chat()
    api = FakeBotApi()
    api.updates = [
        ask(40, f"/t@ulbi_test_bot {ticket_key}", from_id=ASKER, thread_id=55, is_topic=True)
    ]

    assert (await tick(api)).ok is True

    (body,) = api.sent_to(TEAM_CHAT)
    assert body["message_thread_id"] == 55
    assert body["reply_parameters"]["message_id"] == 40


async def test_a_reply_thread_is_not_a_topic(ticket_key):
    await bind_team_chat()
    api = FakeBotApi()
    api.updates = [ask(41, f"/t@ulbi_test_bot {ticket_key}", from_id=ASKER, thread_id=55)]

    assert (await tick(api)).ok is True

    (body,) = api.sent_to(TEAM_CHAT)
    assert "message_thread_id" not in body
    assert body["reply_parameters"]["message_id"] == 41


async def test_an_unbound_group_gets_nothing(ticket_key):
    api = FakeBotApi()
    api.updates = [ask(50, f"/t@ulbi_test_bot {ticket_key}", from_id=ASKER)]

    assert (await tick(api)).ok is True

    assert api.bodies("sendMessage") == []
    assert await _offset() == 51


async def test_another_group_than_the_team_chat_gets_nothing(ticket_key):
    await bind_team_chat()
    api = FakeBotApi()
    api.updates = [ask(52, f"/t@ulbi_test_bot {ticket_key}", chat_id=-100999, from_id=ASKER)]

    assert (await tick(api)).ok is True

    assert api.bodies("sendMessage") == []


async def test_a_broken_binding_gets_nothing(ticket_key):
    await bind_team_chat(broken="bot_removed")
    api = FakeBotApi()
    api.updates = [ask(53, f"/t@ulbi_test_bot {ticket_key}", from_id=ASKER)]

    assert (await tick(api)).ok is True

    assert api.bodies("sendMessage") == []


async def test_another_bots_command_and_plain_text_are_silent(ticket_key, caplog):
    await bind_team_chat()
    caplog.set_level(logging.DEBUG)
    for name in ("markdown_it", "aiosqlite"):
        logging.getLogger(name).setLevel(logging.INFO)
    api = FakeBotApi()
    api.updates = [
        ask(60, f"/t@other_bot {ticket_key}", from_id=ASKER),
        ask(61, f"what about {ticket_key}?", from_id=ASKER),
    ]

    assert (await tick(api)).ok is True

    assert api.bodies("sendMessage") == []
    assert await _offset() == 62
    assert ticket_key not in caplog.text
    assert "other_bot" not in caplog.text


async def test_a_failing_query_answers_the_generic_line_and_keeps_the_batch(
    ticket_key, monkeypatch, caplog
):
    await bind_team_chat()

    async def boom(db, intent, batch):
        raise RuntimeError(f"secret detail {ticket_key}")

    monkeypatch.setitem(telegram_query_service.HANDLERS, "t", boom)
    api = FakeBotApi()
    api.updates = [ask(70, f"/t@ulbi_test_bot {ticket_key}", from_id=ASKER)]

    with caplog.at_level(logging.WARNING, logger="tracker.worker"):
        assert (await tick(api)).ok is True

    (body,) = api.sent_to(TEAM_CHAT)
    assert body["text"] == "Something went wrong. Try again later."
    assert body["reply_parameters"]["message_id"] == 70
    assert await _offset() == 71
    lines = [r.getMessage() for r in caplog.records if "query" in r.getMessage()]
    assert lines == ["telegram: query t failed: RuntimeError"]
    assert "secret detail" not in caplog.text


async def test_a_failing_answers_session_never_stops_the_batch(ticket_key, monkeypatch, caplog):
    await bind_team_chat()

    async def boom(db, *, now):
        raise RuntimeError("no batch")

    monkeypatch.setattr(telegram_query_service, "open_batch", boom)
    api = FakeBotApi()
    api.updates = [ask(80, f"/t@ulbi_test_bot {ticket_key}", from_id=ASKER)]

    with caplog.at_level(logging.WARNING, logger="tracker.worker"):
        assert (await tick(api)).ok is True

    assert api.bodies("sendMessage") == []
    assert await _offset() == 81
    assert "telegram: queries failed: RuntimeError" in caplog.text
    assert "no batch" not in caplog.text


async def test_at_most_five_answers_per_tick(ticket_key):
    await bind_team_chat()
    api = FakeBotApi()
    api.updates = [
        ask(90 + i, f"/t@ulbi_test_bot {ticket_key}", from_id=ASKER + i) for i in range(7)
    ]

    assert (await tick(api)).ok is True

    assert len(api.sent_to(TEAM_CHAT)) == telegram_queries.MAX_ANSWERS_PER_TICK == 5
    assert await _offset() == 97


async def test_help_in_the_team_chat_answers_the_command_list():
    await bind_team_chat()
    api = FakeBotApi()
    api.updates = [ask(100, "/help@ulbi_test_bot", from_id=ASKER, thread_id=7, is_topic=True)]

    assert (await tick(api)).ok is True

    (body,) = api.sent_to(TEAM_CHAT)
    assert body["text"] == help_text("team", "ulbi_test_bot")
    assert body["reply_parameters"] == {"message_id": 100, "allow_sending_without_reply": True}
    assert body["message_thread_id"] == 7
    assert "parse_mode" not in body


# ── private chats (D-02, BOTQ-02) ────────────────────────────────────────────

PRIVATE = 777


async def test_tracer_a_linked_teammate_gets_the_card_in_private(member, ticket_key):
    await link(member, PRIVATE)
    api = FakeBotApi()
    api.updates = [private_text(1, PRIVATE, f"/t {ticket_key}")]

    assert (await tick(api)).ok is True

    (body,) = api.sent_to(PRIVATE)
    assert body["text"].startswith(f"{ticket_key} · Login form\n")
    assert body["text"].endswith(_link_of(ticket_key))
    assert body["reply_parameters"] == {"message_id": 1, "allow_sending_without_reply": True}
    assert "message_thread_id" not in body
    assert "parse_mode" not in body
    assert await _offset() == 2


async def test_an_unlinked_private_chat_gets_the_fixed_help_text(member, ticket_key):
    await link(member, PRIVATE)
    api = FakeBotApi()
    api.updates = [private_text(2, PRIVATE + 1, f"/t {ticket_key}")]

    assert (await tick(api)).ok is True

    assert [b["text"] for b in api.sent_to(PRIVATE + 1)] == [telegram_service.HELP_TEXT]
    assert api.sent_to(PRIVATE) == []


async def test_the_bot_suffix_is_accepted_in_private_and_another_bots_is_not(member, ticket_key):
    await link(member, PRIVATE)
    api = FakeBotApi()
    api.updates = [private_text(3, PRIVATE, f"/t@ulbi_test_bot {ticket_key}")]
    assert (await tick(api)).ok is True
    (body,) = api.sent_to(PRIVATE)
    assert body["text"].startswith(f"{ticket_key} · ")

    other = FakeBotApi()
    other.updates = [private_text(4, PRIVATE, f"/t@other_bot {ticket_key}")]
    assert (await tick(other)).ok is True
    assert all(not b["text"].startswith(ticket_key) for b in other.sent_to(PRIVATE))
    assert all("reply_parameters" not in b for b in other.sent_to(PRIVATE))


PRIVATE_HELP = help_text("private", "ulbi_test_bot")


@pytest.mark.parametrize(
    "text", ["hello", "/unknown", "/bindchat@ulbi_test_bot sometoken123", "/start", "/t@other_bot"]
)
async def test_a_linked_chat_gets_the_command_list_for_anything_else(member, text):
    """D-20: a linked chat is told what it can ask; the list still says how to disconnect."""
    await link(member, PRIVATE)
    api = FakeBotApi()
    api.updates = [private_text(5, PRIVATE, text)]

    assert (await tick(api)).ok is True

    (body,) = api.sent_to(PRIVATE)
    assert body["text"] == PRIVATE_HELP
    assert "Send /stop to disconnect." in body["text"]
    assert "hello" not in body["text"] and "sometoken123" not in body["text"]
    assert "parse_mode" not in body


async def test_help_in_a_linked_chat_answers_the_command_list_as_a_reply(member):
    await link(member, PRIVATE)
    api = FakeBotApi()
    api.updates = [private_text(6, PRIVATE, "/help")]

    assert (await tick(api)).ok is True

    (body,) = api.sent_to(PRIVATE)
    assert body["text"] == PRIVATE_HELP
    assert body["reply_parameters"] == {"message_id": 6, "allow_sending_without_reply": True}


@pytest.mark.parametrize("text", ["/help", "/start", "hello"])
async def test_an_unlinked_chat_keeps_the_fixed_help_text(member, text):
    await link(member, PRIVATE)
    api = FakeBotApi()
    api.updates = [private_text(7, PRIVATE + 1, text)]

    assert (await tick(api)).ok is True

    assert [b["text"] for b in api.sent_to(PRIVATE + 1)] == [telegram_service.HELP_TEXT]
