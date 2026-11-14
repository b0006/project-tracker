"""The answers to the bot's query commands (Phase 10, ADR 0028, D-05, D-06, D-14, D-19, D-22).

The poll's transaction only records `QueryIntent`s; after its commit `compute` opens ONE short
session for the batch: `cycle_service.ensure_current` first (several read models call it, and its
lazy week close must commit, never roll back), then each intent in its own savepoint, where
`telegram_query_service.still_allowed` checks the gate again and `answer` builds the text. Then
it commits and closes, and only then does the poll send (no network call while the session is
open, none of it held across a send).

A gate that says no, or fails, answers nothing. A handler that raises is rolled back alone,
logged as `telegram: query <command> failed: <Class>` (the command is from the parser's
allow-list; never the text, the arguments, an id or a name) and answered with one generic line.
A failure of the session itself (e.g. `ensure_current`) is logged by class and answers nothing;
its questions are lost and counted for the drop line (IN-05). It never touches the poll's own
replies, the bind or the offset of the same batch: those went out before the session opened.

At most `MAX_ANSWERS_PER_TICK` intents are answered per batch. The session opens only with
`MIN_COMPUTE_ROOM_SECONDS` left before its deadline, and every intent starts only with that much
left (the poll passes a deadline that keeps the answers' send budget free, WR-01); an intent not
reached goes back to the front of its chat's queue (`requeue`) and is answered on a later tick.
Imported only by `worker/telegram.py`.

Pacing (D-07, D-18): the poll does not answer a batch's intents directly. `admit` puts them in a
small per-chat queue in arrival order, and every poll (also one whose `getUpdates` brought
nothing new) asks `take_due` for the questions to answer now: at most one per chat per tick, none
for a chat that gets a bind or help reply this tick (`busy`), the team chat at most once per
`TEAM_SPACING_SECONDS` and a private chat once per `PRIVATE_SPACING_SECONDS`, the chats with the
oldest waiting question first, at most `cap` in all. So a quick follow-up is answered a tick or
two later instead of being lost, and an answer never crowds a chat into Telegram's flood control.

All of it lives in this process's memory only: a restart drops the queue (and the limits), which
is accepted with exactly one worker (ADR 0016, ADR 0028). A question is answered at most once: it
leaves the queue when it is taken, so a crash after that loses it rather than answering twice.
A question taken but not answered because the tick ran out of time (its turn in the session, or
its send, never started) goes back (`requeue`); one whose session failed, or whose send was cut
half-way (it may have arrived), is lost and counted for the drop line (`lose`, IN-05).
"""

from __future__ import annotations

import logging
import math
import time
from collections import deque
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ..integrations import telegram_cards
from ..services import cycle_service, telegram_query_service
from ..services.telegram_service import QueryIntent, Reply
from .scheduler import SessionFactory

log = logging.getLogger("tracker.worker")

# Intents answered per batch at most; the rest wait in their chats' queues (`requeue`).
MAX_ANSWERS_PER_TICK = 5
# The answers' session opens only with at least this much of the step left.
MIN_COMPUTE_ROOM_SECONDS = 1.0

# The least time between two answers in one chat (D-07: Telegram allows about one message a
# second per chat and about 20 a minute per group).
TEAM_SPACING_SECONDS = 3.0
PRIVATE_SPACING_SECONDS = 1.0

# The questions admitted per sliding minute (D-07): the team chat (Telegram allows about 20
# messages a minute in a group), one asker in any chat, one private chat.
TEAM_PER_MINUTE = 15
USER_PER_MINUTE = 6
PRIVATE_PER_MINUTE = 10
WINDOW_SECONDS = 60.0
# The queue's bounds (D-18): waiting per chat, waiting in all, and the longest wait.
QUEUE_PER_CHAT = 5
QUEUE_TOTAL = 20
QUEUE_MAX_AGE_SECONDS = 60.0
# The count-only drop line is written at most this often.
DROP_LOG_EVERY_SECONDS = 60.0

# The clock for the step deadline and the pacing; a seam for the tests.
_clock = time.monotonic

# Process state, reset by a restart (and by `_reset`): the waiting questions per chat, in arrival
# order with the time they arrived; when each chat was last answered; the admission times per
# window key (("team", chat), ("user", asker), ("private", chat)); the questions dropped since the
# last drop line, and when that line was written.
_waiting: dict[int, deque[tuple[float, QueryIntent]]] = {}
_last_answer: dict[int, float] = {}
_windows: dict[tuple[str, int], deque[float]] = {}
_dropped = 0
_drop_logged_at: float | None = None
# The questions the last `take_due` took, per chat (one per chat a tick): the question, when it
# arrived and the chat's answer stamp before it was taken, so `requeue` can put one back as it was.
_taken: dict[int, tuple[QueryIntent, float, float | None]] = {}


def _reset() -> None:
    """Forget the process state, as a restart does (the tests call it before each test)."""
    global _dropped, _drop_logged_at
    _waiting.clear()
    _last_answer.clear()
    _windows.clear()
    _taken.clear()
    _dropped = 0
    _drop_logged_at = None


def _spacing(intent: QueryIntent) -> float:
    return TEAM_SPACING_SECONDS if intent.scope == "team" else PRIVATE_SPACING_SECONDS


def _limits(intent: QueryIntent) -> list[tuple[tuple[str, int], int]]:
    """The windows `intent` counts in, each with its per-minute limit."""
    chat = ("team", TEAM_PER_MINUTE) if intent.scope == "team" else ("private", PRIVATE_PER_MINUTE)
    return [((chat[0], intent.chat_id), chat[1]), (("user", intent.asker), USER_PER_MINUTE)]


def _window(key: tuple[str, int], now: float) -> deque[float]:
    """The admissions of `key` within the last `WINDOW_SECONDS`, older ones forgotten."""
    stamps = _windows.setdefault(key, deque())
    while stamps and now - stamps[0] >= WINDOW_SECONDS:
        stamps.popleft()
    return stamps


def _drop(count: int = 1) -> None:
    global _dropped
    _dropped += count


def lose(count: int) -> None:
    """Count `count` questions that were taken and will never be answered (their session failed,
    or their send was cut half-way and may have arrived) for the count-only drop line (IN-05)."""
    if count > 0:
        _drop(count)


def requeue(chat_ids: Iterable[int]) -> None:
    """Put the question `take_due` took for each of `chat_ids` back at the front of its chat's
    queue, with its arrival time, and give the chat its answer stamp from before, so a question
    the tick had no time left for is answered on a later tick instead of being lost (WR-01,
    IN-05). It still leaves the queue once it waited `QUEUE_MAX_AGE_SECONDS`. A chat with no
    taken question is skipped; each question goes back at most once."""
    for chat_id in chat_ids:
        taken = _taken.pop(chat_id, None)
        if taken is None:
            continue
        intent, arrived, stamp = taken
        _waiting.setdefault(chat_id, deque()).appendleft((arrived, intent))
        if stamp is None:
            _last_answer.pop(chat_id, None)
        else:
            _last_answer[chat_id] = stamp


def admit(intents: list[QueryIntent]) -> None:
    """Queue a batch's intents, in arrival order, to be answered by `take_due`. A question over
    a per-minute window it counts in, or over a queue bound, is dropped silently (counted for
    the drop line, never answered); a dropped one takes no place in any window."""
    now = _clock()
    for intent in intents:
        limits = _limits(intent)
        windows = [(_window(key, now), limit) for key, limit in limits]
        queue = _waiting.get(intent.chat_id)
        waiting = sum(len(q) for q in _waiting.values())
        if (
            any(len(stamps) >= limit for stamps, limit in windows)
            or (queue is not None and len(queue) >= QUEUE_PER_CHAT)
            or waiting >= QUEUE_TOTAL
        ):
            _drop()
            continue
        for stamps, _ in windows:
            stamps.append(now)
        _waiting.setdefault(intent.chat_id, deque()).append((now, intent))
    for key in list(_windows):  # keep the state as small as the last minute's traffic
        if not _window(key, now):
            del _windows[key]


def log_drops() -> None:
    """Write `telegram: queries dropped by rate limit (N)` at INFO when questions were dropped
    and no such line was written in the last `DROP_LOG_EVERY_SECONDS`. The count only: never a
    chat, an asker, a command or a text (D-13). Called once per poll."""
    global _dropped, _drop_logged_at
    now = _clock()
    if _dropped <= 0:
        return
    if _drop_logged_at is not None and now - _drop_logged_at < DROP_LOG_EVERY_SECONDS:
        return
    log.info("telegram: queries dropped by rate limit (%d)", _dropped)
    _dropped = 0
    _drop_logged_at = now


def take_due(*, busy: set[int], cap: int) -> list[QueryIntent]:
    """The questions to answer this tick, taken out of the queue: at most one per chat, none for
    a chat in `busy` (it gets a poll reply this tick) or still inside its spacing, the chats with
    the oldest waiting question first, at most `cap`. A question that waited longer than
    `QUEUE_MAX_AGE_SECONDS` is dropped (counted) instead of answered. The taken ones are
    remembered until the next call, for `requeue`."""
    now = _clock()
    _taken.clear()
    for chat_id in list(_waiting):
        queue = _waiting[chat_id]
        while queue and now - queue[0][0] > QUEUE_MAX_AGE_SECONDS:
            queue.popleft()
            _drop()
        if not queue:
            del _waiting[chat_id]
    due: list[QueryIntent] = []
    for chat_id in sorted(_waiting, key=lambda c: _waiting[c][0][0]):
        if len(due) >= cap:
            break
        if chat_id in busy:
            continue
        queue = _waiting[chat_id]
        _, intent = queue[0]
        if now - _last_answer.get(chat_id, -math.inf) < _spacing(intent):
            continue
        arrived, _ = queue.popleft()
        if not queue:
            del _waiting[chat_id]
        _taken[chat_id] = (intent, arrived, _last_answer.get(chat_id))
        _last_answer[chat_id] = now
        due.append(intent)
    return due


async def _answer_one(
    db: AsyncSession, intent: QueryIntent, batch: telegram_query_service.Batch
) -> str | None:
    try:
        async with db.begin_nested():
            allowed = await telegram_query_service.still_allowed(db, intent)
    except Exception as exc:
        log.warning("telegram: query gate failed: %s", type(exc).__name__)
        return None
    if not allowed:
        return None
    try:
        async with db.begin_nested():
            return await telegram_query_service.answer(db, intent, batch=batch)
    except Exception as exc:  # one failing query never stops the others
        log.warning("telegram: query %s failed: %s", intent.command, type(exc).__name__)
        return telegram_cards.GENERIC_ERROR


async def compute(
    session_factory: SessionFactory,
    intents: list[QueryIntent],
    *,
    now: datetime,
    deadline: float,
) -> list[Reply]:
    """The replies answering `intents`, computed in one committed session. `deadline` is when
    the answers must be ready (the poll keeps its send budget after it): the session opens and
    each intent starts only with `MIN_COMPUTE_ROOM_SECONDS` left, and the intents not reached go
    back to their chats' queues (`requeue`). [] when the session fails: its intents are lost and
    counted (`lose`)."""
    if not intents:
        return []
    if deadline - _clock() < MIN_COMPUTE_ROOM_SECONDS:
        requeue(i.chat_id for i in intents)
        return []
    answers: list[Reply] = []
    reached = 0
    try:
        async with session_factory() as db:  # [one txn] the batch's answers, read only
            await cycle_service.ensure_current(db, now)
            batch = await telegram_query_service.open_batch(db, now=now)
            for intent in intents:
                if (
                    reached >= MAX_ANSWERS_PER_TICK
                    or deadline - _clock() < MIN_COMPUTE_ROOM_SECONDS
                ):
                    break  # out of time: the rest wait for a later tick (WR-01)
                reached += 1
                text = await _answer_one(db, intent, batch)
                if text:
                    answers.append(
                        Reply(
                            intent.chat_id,
                            text,
                            thread_id=intent.thread_id,
                            reply_to=intent.reply_to,
                        )
                    )
            await db.commit()
    except Exception as exc:
        log.warning("telegram: queries failed: %s", type(exc).__name__)
        lose(len(intents))
        return []
    requeue(i.chat_id for i in intents[reached:])
    return answers
