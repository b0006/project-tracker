"""The bot's pacing (Phase 10, ADR 0028, BOTQ-05; D-07, D-18): a question asked while its chat
is still inside its spacing waits in an in-memory per-chat queue and is answered on a later tick,
even when that tick's `getUpdates` brings nothing new; at most one answer per chat per tick, at
most `MAX_ANSWERS_PER_TICK` per tick, and none for a chat that gets a bind or help reply in the
same tick.

The limits (D-07): the team chat takes at most 15 questions a minute, one asker 6 (any chat), one
private chat 10; a chat's queue holds at most 5, the whole queue 20, and a question that waited
over 60 s is dropped. A dropped question gets no reply; the worker logs one count-only INFO line
a minute at most. The menu (D-12): `setMyCommands` for the default scope and for every group,
after a successful `getMe`, never blocking the poll.

The pacing clock (`telegram_queries._clock`) is a fake one each test moves by hand. Every
Telegram client runs on the fake Bot API (`telegram_helpers`): no test reaches Telegram.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta

import httpx
import pytest
from httpx import AsyncClient

from src.core.bot_commands import COMMANDS
from src.core.db import SessionLocal
from src.integrations.telegram_client import TelegramClient
from src.models import User
from src.services import telegram_query_service, telegram_service
from src.services.telegram_service import QueryIntent
from src.worker import loop, telegram_queries
from src.worker import telegram as tg_worker

from .telegram_helpers import FAKE_TOKEN, FakeBotApi, err, private_text
from .telegram_query_helpers import (
    NOW,
    TEAM_CHAT,
    ask,
    bind_team_chat,
    fresh_process_state,
    link,
    tick,
)
from .test_reports import _travel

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


async def test_a_tick_with_no_room_for_answers_leaves_the_question_waiting(
    keys, clock, monkeypatch
):
    first, _ = keys
    await bind_team_chat()
    api = FakeBotApi()
    api.updates = [ask(1, f"/t@ulbi_test_bot {first}", from_id=ASKER)]
    # Less of the step left than the answers' session needs: nothing is taken from the queue.
    monkeypatch.setattr(telegram_queries, "MIN_COMPUTE_ROOM_SECONDS", 10_000.0)
    assert (await tick(api)).ok is True
    assert api.sent_to(TEAM_CHAT) == []
    assert len(telegram_queries._waiting[TEAM_CHAT]) == 1

    monkeypatch.setattr(telegram_queries, "MIN_COMPUTE_ROOM_SECONDS", 1.0)
    clock.at(1)
    assert (await tick(api, now=_later(1))).ok is True
    assert _cards(api.sent_to(TEAM_CHAT)) == [(first, 1)]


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


# ── the poll's replies before the answers, and no question lost to time (WR-01, IN-05) ──


async def test_a_bind_confirmation_goes_out_before_the_answers_session(
    keys, member, clock, monkeypatch
):
    """WR-01: the confirmation is sent before the answers' session opens, so a slow session (a
    write lock, a week close) can never starve it."""
    first, _ = keys
    await bind_team_chat()
    token = await _token_for(member)
    api = FakeBotApi()
    api.updates = [
        private_text(1, 777, "/start " + token),
        ask(2, f"/t@ulbi_test_bot {first}", from_id=ASKER),
    ]
    sent_before: list[list[int]] = []
    real_compute = telegram_queries.compute

    async def watching(*args, **kwargs):
        sent_before.append([b["chat_id"] for b in api.bodies("sendMessage")])
        return await real_compute(*args, **kwargs)

    monkeypatch.setattr(telegram_queries, "compute", watching)
    assert (await tick(api)).ok is True

    assert sent_before == [[777]]  # the confirmation was already out when the session opened
    (confirmation,) = api.sent_to(777)
    assert confirmation["text"].startswith("Connected to Ulbi Tracker as Member.")
    assert _cards(api.sent_to(TEAM_CHAT)) == [(first, 2)]


async def test_an_overrunning_answers_session_never_loses_the_confirmation(
    keys, member, clock, monkeypatch
):
    """WR-01: the session runs past the step's deadline; the confirmation is already out, and
    the question the session never reached waits in its queue instead of being lost."""
    first, _ = keys
    await bind_team_chat()
    token = await _token_for(member)
    api = FakeBotApi()
    api.updates = [
        private_text(1, 777, "/start " + token),
        ask(2, f"/t@ulbi_test_bot {first}", from_id=ASKER),
    ]
    real_open_batch = telegram_query_service.open_batch

    async def slow_open_batch(db, *, now):
        # The session spent the whole step (e.g. a write lock): past the step's real deadline.
        clock.at(time.monotonic() + 3600)
        return await real_open_batch(db, now=now)

    monkeypatch.setattr(telegram_query_service, "open_batch", slow_open_batch)
    assert (await tick(api)).ok is True

    (confirmation,) = api.sent_to(777)
    assert confirmation["text"].startswith("Connected to Ulbi Tracker as Member.")
    assert api.sent_to(TEAM_CHAT) == []
    assert [q.reply_to for _, q in telegram_queries._waiting[TEAM_CHAT]] == [2]
    assert TEAM_CHAT not in telegram_queries._last_answer  # its spacing as before it was taken
    assert telegram_queries._dropped == 0

    monkeypatch.setattr(telegram_query_service, "open_batch", real_open_batch)
    clock.at(1)  # the next tick, a second after the question arrived
    assert (await tick(api, now=_later(1))).ok is True
    assert _cards(api.sent_to(TEAM_CHAT)) == [(first, 2)]


async def test_the_session_checks_the_time_before_each_question(clock, monkeypatch):
    """WR-01: each question starts only with `MIN_COMPUTE_ROOM_SECONDS` left; the one not
    reached goes back to the front of its queue with its arrival time and spacing."""
    await bind_team_chat()

    async def allowed(db, intent):
        return True

    async def slow(db, intent, batch):
        clock.at(clock.now + 1.0)
        return f"answer {intent.reply_to}"

    monkeypatch.setattr(telegram_query_service, "still_allowed", allowed)
    monkeypatch.setitem(telegram_query_service.HANDLERS, "who", slow)
    telegram_queries.admit([_intent(n=1), _intent(701, asker=701, n=2)])
    due = telegram_queries.take_due(busy=set(), cap=telegram_queries.MAX_ANSWERS_PER_TICK)
    assert [q.reply_to for q in due] == [1, 2]

    deadline = clock.now + telegram_queries.MIN_COMPUTE_ROOM_SECONDS + 0.5
    answers = await telegram_queries.compute(SessionLocal, due, now=NOW, deadline=deadline)

    assert [(a.chat_id, a.reply_to) for a in answers] == [(TEAM_CHAT, 1)]
    assert [(t, q.reply_to) for t, q in telegram_queries._waiting[701]] == [(0.0, 2)]
    assert 701 not in telegram_queries._last_answer
    assert telegram_queries._dropped == 0
    assert [q.reply_to for q in _serve(clock, clock.now)] == [2]


async def test_a_failed_answers_session_counts_its_questions_in_the_drop_line(
    keys, clock, monkeypatch, caplog
):
    """IN-05: the questions of a failed session are lost; the drop line counts them."""
    first, _ = keys
    await bind_team_chat()

    async def boom(db, *, now):
        raise RuntimeError("no batch")

    monkeypatch.setattr(telegram_query_service, "open_batch", boom)
    api = FakeBotApi()
    api.updates = [ask(1, f"/t@ulbi_test_bot {first}", from_id=ASKER)]
    with caplog.at_level(logging.INFO, logger="tracker.worker"):
        assert (await tick(api)).ok is True

    assert api.sent_to(TEAM_CHAT) == []
    assert TEAM_CHAT not in telegram_queries._waiting
    assert _drop_lines(caplog) == [f"{DROPPED} (1)"]


async def test_answers_the_send_budget_has_no_room_for_wait_and_a_cut_one_is_counted(
    keys, member, clock, monkeypatch, caplog
):
    """IN-05: the first answer's send is cut half-way (it may have arrived: counted, never sent
    again); the second never started, so it goes back to its queue and is answered later."""
    first, _ = keys
    await bind_team_chat()
    await link(member, 701)
    monkeypatch.setattr(tg_worker, "REPLY_BUDGET_SECONDS", 0.15)
    api = FakeBotApi()
    api.updates = [
        ask(1, f"/t@ulbi_test_bot {first}", from_id=ASKER),
        private_text(2, 701, f"/t {first}"),
    ]

    async def slow(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/sendMessage"):
            await asyncio.sleep(0.3)
        return api(request)

    client = TelegramClient(
        FAKE_TOKEN, transport=httpx.MockTransport(slow), api_base="https://api.telegram.org"
    )
    try:
        with _travel(NOW), caplog.at_level(logging.INFO, logger="tracker.worker"):
            result = await loop.tick(
                now=NOW, session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
            )
    finally:
        await client.aclose()
    assert result.ok is True
    assert api.bodies("sendMessage") == []  # the first send was cut before the fake saw it
    assert _drop_lines(caplog) == [f"{DROPPED} (1)"]
    assert TEAM_CHAT not in telegram_queries._waiting
    assert [q.reply_to for _, q in telegram_queries._waiting[701]] == [2]

    monkeypatch.setattr(tg_worker, "REPLY_BUDGET_SECONDS", 3.0)
    clock.at(1)
    assert (await tick(api, now=_later(1))).ok is True
    assert _cards(api.sent_to(701)) == [(first, 2)]
    assert api.sent_to(TEAM_CHAT) == []  # the cut one is never sent twice


# ── the per-minute limits, the queue bounds and the drop log (D-07, D-18) ─────

DROPPED = "telegram: queries dropped by rate limit"


def _intent(chat_id: int = TEAM_CHAT, *, asker: int = ASKER, n: int = 1) -> QueryIntent:
    return QueryIntent(
        chat_id=chat_id,
        thread_id=None,
        reply_to=n,
        scope="team" if chat_id == TEAM_CHAT else "private",
        asker=asker,
        user_id=None,
        command="who",
        args=(),
        raw="",
    )


def _drop_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if DROPPED in r.getMessage()]


async def test_one_asker_gets_six_questions_a_minute(keys, clock, caplog):
    first, _ = keys
    await bind_team_chat()
    api = FakeBotApi()
    with caplog.at_level(logging.INFO, logger="tracker.worker"):
        # Two questions a tick, 3 s apart: the seventh and the eighth are over the asker's six.
        for t in range(4):
            clock.at(3 * t)
            api.updates = [
                ask(10 + 2 * t, f"/t@ulbi_test_bot {first}", from_id=ASKER),
                ask(11 + 2 * t, f"/t@ulbi_test_bot {first}", from_id=ASKER),
            ]
            assert (await tick(api, now=_later(3 * t))).ok is True
        for t in range(4, 9):  # nothing new arrives; the waiting ones go out one by one
            clock.at(3 * t)
            assert (await tick(api, now=_later(3 * t))).ok is True

    answered = [m for _, m in _cards(api.sent_to(TEAM_CHAT))]
    assert answered == [10, 11, 12, 13, 14, 15]
    assert _drop_lines(caplog) == [f"{DROPPED} (2)"]
    assert all(r.levelno == logging.INFO for r in caplog.records if DROPPED in r.getMessage())


def _serve(clock: FakeClock, seconds: float) -> list[QueryIntent]:
    clock.at(seconds)
    return telegram_queries.take_due(busy=set(), cap=telegram_queries.MAX_ANSWERS_PER_TICK)


def test_the_team_chat_takes_fifteen_questions_a_minute(clock):
    answered = []
    for i in range(16):  # sixteen askers, one question every 3 s: all within one minute
        clock.at(3 * i)
        telegram_queries.admit([_intent(asker=1000 + i, n=i)])
        answered += _serve(clock, 3 * i)
    assert [q.reply_to for q in answered] == list(range(15))
    assert telegram_queries._dropped == 1


def test_a_chat_queue_holds_five_and_the_rest_of_the_batch_is_dropped(clock):
    telegram_queries.admit([_intent(asker=1000 + i, n=i) for i in range(7)])
    assert telegram_queries._dropped == 2
    answered = []
    for t in range(5):
        answered += _serve(clock, 3 * t)
    assert [q.reply_to for q in answered] == [0, 1, 2, 3, 4]
    # The dropped two never took a place in the team chat's minute: ten more fit.
    telegram_queries.admit([_intent(asker=2000 + i, n=100 + i) for i in range(5)])
    assert telegram_queries._dropped == 2


def test_the_whole_queue_holds_twenty(clock):
    for chat in range(4):  # four private chats with five waiting each: twenty
        telegram_queries.admit([_intent(900 + chat, asker=900 + chat, n=i) for i in range(5)])
    assert telegram_queries._dropped == 0
    telegram_queries.admit([_intent()])  # the twenty-first
    assert telegram_queries._dropped == 1
    assert TEAM_CHAT not in telegram_queries._waiting


@pytest.mark.parametrize(("per_user", "admitted"), [(6, 6), (100, 10)])
def test_a_private_chat_takes_ten_a_minute_and_its_asker_six(
    clock, monkeypatch, per_user, admitted
):
    """The asker's limit binds first; with it raised, the private chat's ten still holds."""
    monkeypatch.setattr(telegram_queries, "USER_PER_MINUTE", per_user)
    answered = []
    for i in range(11):
        clock.at(i)
        telegram_queries.admit([_intent(701, asker=701, n=i)])
        answered += _serve(clock, i)
    assert len(answered) == admitted
    assert telegram_queries._dropped == 11 - admitted


def test_a_question_that_waited_over_a_minute_is_dropped(clock):
    telegram_queries.admit([_intent(701, asker=701)])
    clock.at(30)
    assert telegram_queries.take_due(busy={701}, cap=5) == []  # waiting behind a reply
    assert telegram_queries._dropped == 0
    assert _serve(clock, telegram_queries.QUEUE_MAX_AGE_SECONDS + 1) == []
    assert telegram_queries._dropped == 1
    assert telegram_queries._waiting == {}


def test_the_drop_line_is_written_at_most_once_a_minute_with_the_count_only(clock, caplog):
    with caplog.at_level(logging.INFO, logger="tracker.worker"):
        telegram_queries.admit([_intent(asker=1000 + i, n=i) for i in range(7)])  # 2 dropped
        telegram_queries.log_drops()
        assert _drop_lines(caplog) == [f"{DROPPED} (2)"]

        clock.at(10)
        telegram_queries.admit([_intent(asker=2000 + i, n=i) for i in range(3)])  # 3 more
        telegram_queries.log_drops()
        clock.at(59)
        telegram_queries.log_drops()
        assert _drop_lines(caplog) == [f"{DROPPED} (2)"]

        clock.at(60)
        telegram_queries.log_drops()
        telegram_queries.log_drops()
        assert _drop_lines(caplog) == [f"{DROPPED} (2)", f"{DROPPED} (3)"]

        clock.at(200)
        telegram_queries.log_drops()  # nothing dropped since: no line
    assert _drop_lines(caplog) == [f"{DROPPED} (2)", f"{DROPPED} (3)"]
    for record in caplog.records:
        line = record.getMessage()
        assert str(TEAM_CHAT) not in line and str(ASKER) not in line, line
        assert "1000" not in line and "who" not in line, line


def test_the_windows_have_room_again_after_a_minute(clock):
    for i in range(6):
        clock.at(i)
        telegram_queries.admit([_intent(701, asker=701, n=i)])
        assert len(_serve(clock, i)) == 1
    clock.at(30)
    telegram_queries.admit([_intent(701, asker=701, n=6)])
    assert telegram_queries._dropped == 1
    clock.at(66)
    telegram_queries.admit([_intent(701, asker=701, n=7)])
    assert telegram_queries._dropped == 1
    assert [q.reply_to for q in _serve(clock, 66)] == [7]


def test_reset_forgets_the_queue_the_windows_and_the_count(clock):
    telegram_queries.admit([_intent(asker=1000 + i, n=i) for i in range(7)])
    telegram_queries._reset()
    assert telegram_queries._waiting == {}
    assert telegram_queries._dropped == 0
    for i in range(5):
        telegram_queries.admit([_intent(asker=ASKER, n=i)])
    assert telegram_queries._dropped == 0


# ── the command menu (D-12) ──────────────────────────────────────────────────


def _menus(api: FakeBotApi) -> list[dict]:
    return api.bodies("setMyCommands")


async def test_the_menu_is_published_after_getme_on_a_fresh_process():
    api = FakeBotApi()
    assert (await tick(api)).ok is True

    default, groups = _menus(api)
    assert default["scope"] == {"type": "default"}
    assert groups["scope"] == {"type": "all_group_chats"}
    names = [spec.name for spec in COMMANDS]
    assert [c["command"] for c in default["commands"]] == [*names, "stop"]
    assert [c["command"] for c in groups["commands"]] == names
    assert len(default["commands"]) == 16 and len(groups["commands"]) == 15
    assert default["commands"][-1] == {"command": "stop", "description": "Disconnect this chat"}
    for entry in default["commands"]:
        assert entry["command"] == entry["command"].lower()
        assert 3 <= len(entry["description"]) <= 256
    assert [c["description"] for c in groups["commands"]] == [s.description for s in COMMANDS]
    methods = api.methods()
    first, second = (i for i, m in enumerate(methods) if m == "setMyCommands")
    assert methods.index("getMe") < first < second < methods.index("getUpdates")


async def test_the_menu_is_published_again_only_with_the_daily_getme(monkeypatch):
    api = FakeBotApi()
    assert (await tick(api)).ok is True
    assert len(_menus(api)) == 2

    assert (await tick(api, now=_later(5))).ok is True
    assert len(_menus(api)) == 2

    stale = time.monotonic() - tg_worker.BOT_REFRESH.total_seconds() - 1
    monkeypatch.setattr(tg_worker, "_getme_at", stale)
    assert (await tick(api, now=_later(10))).ok is True
    assert api.methods().count("getMe") == 2
    assert [b["scope"]["type"] for b in _menus(api)] == [
        "default",
        "all_group_chats",
        "default",
        "all_group_chats",
    ]


async def test_a_failing_menu_call_is_logged_by_code_and_never_stops_the_poll(member, caplog):
    token = await _token_for(member)
    api = FakeBotApi()
    api.answers["setMyCommands"].append(err(500, "Internal Server Error"))
    api.updates = [private_text(1, 777, "/start " + token)]

    with caplog.at_level(logging.INFO, logger="tracker.worker"):
        assert (await tick(api)).ok is True

    lines = [r.getMessage() for r in caplog.records if "setMyCommands" in r.getMessage()]
    assert lines == ["telegram: setMyCommands failed: http_500"]
    assert "getUpdates" in api.methods()
    (confirmation,) = api.sent_to(777)
    assert confirmation["text"].startswith("Connected to Ulbi Tracker as Member.")
    async with SessionLocal() as db:
        assert (await db.get(User, member.id)).telegram_chat_id == 777


async def test_a_refused_token_publishes_no_menu():
    api = FakeBotApi()
    api.answers["getMe"].append(err(401, "Unauthorized"))
    assert (await tick(api)).ok is True
    assert _menus(api) == []
    assert "getUpdates" in api.methods()
