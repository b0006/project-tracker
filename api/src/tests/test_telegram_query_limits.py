"""The bot's pacing (Phase 10, ADR 0028, BOTQ-05; D-07, D-18): a question asked while its chat
is still inside its spacing waits in an in-memory per-chat queue and is answered on a later tick,
even when that tick's `getUpdates` brings nothing new; at most one answer per chat per tick, at
most `MAX_ANSWERS_PER_TICK` per tick, and none for a chat that gets a bind or help reply in the
same tick.

The pacing clock (`telegram_queries._clock`) is a fake one each test moves by hand. Every
Telegram client runs on the fake Bot API (`telegram_helpers`): no test reaches Telegram.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from httpx import AsyncClient

from src.core.db import SessionLocal
from src.models import User
from src.services import telegram_service
from src.worker import telegram_queries

from .telegram_helpers import FakeBotApi, private_text
from .telegram_query_helpers import (
    NOW,
    TEAM_CHAT,
    ask,
    bind_team_chat,
    fresh_process_state,
    link,
    tick,
)

ASKER = 4242
BASE = "/api/v1"


class FakeClock:
    """The pacing clock, in seconds; tests move it with `at`."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def at(self, seconds: float) -> None:
        self.now = seconds


@pytest.fixture(autouse=True)
def clock(tmp_path, monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    fresh_process_state(monkeypatch, tmp_path)
    telegram_queries._reset()
    fake = FakeClock()
    monkeypatch.setattr(telegram_queries, "_clock", fake)
    return fake


async def _ticket(client: AsyncClient, auth: dict, title: str) -> str:
    r = await client.post(f"{BASE}/tickets", json={"title": title, "area": "BACKEND"}, headers=auth)
    assert r.status_code == 201, r.text
    return f"UL-{r.json()['id']}"


@pytest.fixture
async def keys(client: AsyncClient, lead_auth: dict) -> tuple[str, str]:
    return (await _ticket(client, lead_auth, "First"), await _ticket(client, lead_auth, "Second"))


def _cards(bodies: list[dict]) -> list[tuple[str, int]]:
    """Each answer as (the ticket key its card starts with, the message it replies to)."""
    return [
        (b["text"].split(" · ", 1)[0], b["reply_parameters"]["message_id"])
        for b in bodies
        if "reply_parameters" in b
    ]


def _later(seconds: float):
    return NOW + timedelta(seconds=seconds)


async def test_tracer_a_second_question_is_answered_on_the_next_tick(keys, clock):
    first, second = keys
    await bind_team_chat()
    api = FakeBotApi()
    api.updates = [
        ask(1, f"/t@ulbi_test_bot {first}", from_id=ASKER),
        ask(2, f"/t@ulbi_test_bot {second}", from_id=ASKER),
    ]

    assert (await tick(api)).ok is True
    assert _cards(api.sent_to(TEAM_CHAT)) == [(first, 1)]

    # The next getUpdates brings nothing new (offset 3); the waiting question still goes out.
    clock.at(5)
    before = len(api.calls)
    assert (await tick(api, now=_later(5))).ok is True
    assert _cards(api.sent_to(TEAM_CHAT)) == [(first, 1), (second, 2)]
    assert [m for m, _ in api.calls[before:]] == ["getUpdates", "sendMessage"]
    assert api.bodies("getUpdates")[-1]["offset"] == 3

    # Nothing is left: a third tick sends nothing.
    clock.at(10)
    before = len(api.calls)
    assert (await tick(api, now=_later(10))).ok is True
    assert [m for m, _ in api.calls[before:]] == ["getUpdates"]


async def test_the_team_chat_answers_at_most_once_per_three_seconds(keys, clock):
    first, second = keys
    await bind_team_chat()
    api = FakeBotApi()
    api.updates = [
        ask(1, f"/t@ulbi_test_bot {first}", from_id=ASKER),
        ask(2, f"/t@ulbi_test_bot {second}", from_id=ASKER + 1),
    ]
    assert (await tick(api)).ok is True
    assert len(api.sent_to(TEAM_CHAT)) == 1

    clock.at(2)
    assert (await tick(api, now=_later(2))).ok is True
    assert len(api.sent_to(TEAM_CHAT)) == 1  # 2 s after the first answer: still waiting

    clock.at(telegram_queries.TEAM_SPACING_SECONDS)
    assert (await tick(api, now=_later(3))).ok is True
    assert _cards(api.sent_to(TEAM_CHAT)) == [(first, 1), (second, 2)]


async def test_one_answer_per_chat_and_three_chats_in_one_tick(keys, member, lead, clock):
    first, _ = keys
    await bind_team_chat()
    await link(member, 701)
    await link(lead, 702)
    api = FakeBotApi()
    api.updates = [
        ask(1, f"/t@ulbi_test_bot {first}", from_id=ASKER),
        private_text(2, 701, f"/t {first}"),
        private_text(3, 702, f"/t {first}"),
    ]

    assert (await tick(api)).ok is True

    assert _cards(api.sent_to(TEAM_CHAT)) == [(first, 1)]
    assert _cards(api.sent_to(701)) == [(first, 2)]
    assert _cards(api.sent_to(702)) == [(first, 3)]


async def test_six_chats_get_five_answers_now_and_the_sixth_next_tick(keys, mk_user, clock):
    first, _ = keys
    await bind_team_chat()
    chats = []
    for i in range(5):
        user = await mk_user(f"asker{i}", f"Asker {i}")
        await link(user, 800 + i)
        chats.append(800 + i)
    api = FakeBotApi()
    api.updates = [
        ask(1, f"/t@ulbi_test_bot {first}", from_id=ASKER),
        *(private_text(2 + i, chat, f"/t {first}") for i, chat in enumerate(chats)),
    ]

    assert (await tick(api)).ok is True
    answered = [c for c in (TEAM_CHAT, *chats) if api.sent_to(c)]
    assert len(answered) == telegram_queries.MAX_ANSWERS_PER_TICK == 5
    assert answered == [TEAM_CHAT, *chats[:4]]  # the oldest questions first

    clock.at(1)
    assert (await tick(api, now=_later(1))).ok is True
    assert _cards(api.sent_to(chats[4])) == [(first, 6)]
    assert len(api.bodies("sendMessage")) == 6


async def _token_for(user: User) -> str:
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        issued = await telegram_service.issue_link_token(db, user=u, purpose="user_link", now=NOW)
        await db.commit()
        return issued.token


async def test_a_chat_with_a_bind_confirmation_gets_its_answer_next_tick(keys, member, clock):
    first, _ = keys
    token = await _token_for(member)
    api = FakeBotApi()
    api.updates = [
        private_text(1, 777, "/start " + token),
        private_text(2, 777, f"/t {first}"),
    ]

    assert (await tick(api)).ok is True
    (confirmation,) = api.sent_to(777)
    assert confirmation["text"].startswith("Connected to Ulbi Tracker as Member.")

    clock.at(1)
    assert (await tick(api, now=_later(1))).ok is True
    assert _cards(api.sent_to(777)) == [(first, 2)]


async def test_a_chat_with_a_help_reply_gets_its_answer_next_tick(keys, member, clock):
    first, _ = keys
    await link(member, 777)
    api = FakeBotApi()
    api.updates = [
        private_text(1, 777, "hello"),
        private_text(2, 777, f"/t {first}"),
    ]

    assert (await tick(api)).ok is True
    assert [b.get("reply_parameters") for b in api.sent_to(777)] == [None]

    clock.at(1)
    assert (await tick(api, now=_later(1))).ok is True
    assert _cards(api.sent_to(777)) == [(first, 2)]
