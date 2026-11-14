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
"""

from __future__ import annotations

import logging
import time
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

# The clock for the step deadline; a seam for the tests.
_clock = time.monotonic


def _reset() -> None:
    """Forget the process state, as a restart does (the tests call it before each test)."""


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
