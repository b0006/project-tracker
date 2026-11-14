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
A failure of the session itself (e.g. `ensure_current`) is logged by class and answers nothing,
so it never stops the poll's own replies, the bind or the offset of the same batch.

At most `MAX_ANSWERS_PER_TICK` intents are answered per batch, and none when less than
`MIN_COMPUTE_ROOM_SECONDS` of the step is left. Imported only by `worker/telegram.py`.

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
"""

from __future__ import annotations

import logging
import math
import time
from collections import deque
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ..integrations import telegram_cards
from ..services import cycle_service, telegram_query_service
from ..services.telegram_service import QueryIntent, Reply
from .scheduler import SessionFactory

log = logging.getLogger("tracker.worker")

# Intents answered per batch at most; the rest are dropped.
MAX_ANSWERS_PER_TICK = 5
# The answers' session opens only with at least this much of the step left.
MIN_COMPUTE_ROOM_SECONDS = 1.0

# The least time between two answers in one chat (D-07: Telegram allows about one message a
# second per chat and about 20 a minute per group).
TEAM_SPACING_SECONDS = 3.0
PRIVATE_SPACING_SECONDS = 1.0

# The clock for the step deadline and the pacing; a seam for the tests.
_clock = time.monotonic

# Process state, reset by a restart (and by `_reset`): the waiting questions per chat, in arrival
# order with the time they arrived, and when each chat was last answered.
_waiting: dict[int, deque[tuple[float, QueryIntent]]] = {}
_last_answer: dict[int, float] = {}


def _reset() -> None:
    """Forget the process state, as a restart does (the tests call it before each test)."""
    _waiting.clear()
    _last_answer.clear()


def _spacing(intent: QueryIntent) -> float:
    return TEAM_SPACING_SECONDS if intent.scope == "team" else PRIVATE_SPACING_SECONDS


def admit(intents: list[QueryIntent]) -> None:
    """Queue a batch's intents, in arrival order, to be answered by `take_due`."""
    now = _clock()
    for intent in intents:
        _waiting.setdefault(intent.chat_id, deque()).append((now, intent))


def take_due(*, busy: set[int], cap: int) -> list[QueryIntent]:
    """The questions to answer this tick, taken out of the queue: at most one per chat, none for
    a chat in `busy` (it gets a poll reply this tick) or still inside its spacing, the chats with
    the oldest waiting question first, at most `cap`."""
    now = _clock()
    for chat_id in [c for c, q in _waiting.items() if not q]:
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
        queue.popleft()
        if not queue:
            del _waiting[chat_id]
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
    """The replies answering `intents`, computed in one committed session; [] on any failure."""
    if not intents or deadline - _clock() < MIN_COMPUTE_ROOM_SECONDS:
        return []
    answers: list[Reply] = []
    try:
        async with session_factory() as db:  # [one txn] the batch's answers, read only
            await cycle_service.ensure_current(db, now)
            batch = await telegram_query_service.open_batch(db, now=now)
            for intent in intents[:MAX_ANSWERS_PER_TICK]:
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
        return []
    return answers
