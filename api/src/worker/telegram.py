"""The Telegram step (Phase 6, D-13, D-14, D-16, D-26, D-27): the worker step right after the mail
outbox. The worker is the only process that talks to Telegram, and never inside a transaction.

The step runs three sub-steps in order, under one `TELEGRAM_STEP_DEADLINE_SECONDS` budget (A22),
each inside its own try/except that logs the sub-step name and the exception's class name only.
The budget is cooperative, never a hard cut around a sub-step (outbox HI-01): a sub-step whose
turn comes after the deadline is skipped, the poll cuts only its own network calls at the
deadline (no session is open then), and the sender claims a unit only while a whole send still
fits before it, so a send and its record are never cancelled half-way. Logging stays as it was:
never the exception text and never a traceback, which could carry a request URL and so the
token (D-13). A failing sub-step never fails the tick, never stops the next sub-step and never
makes the worker unhealthy (D-27):

- `poll` (below), only with a client;
- `fanout` (`telegram_outbox.fanout_step`), always: with a client the new bell notices become
  `dm` rows; without one (no `TELEGRAM_BOT_TOKEN`) it writes no rows and only moves the
  watermark, so turning Telegram on later never replays history (D-26). It makes no request;
- `send` (`telegram_outbox.send_step`), only with a client: the due DMs go out as one digest
  per chat.

Without a client the step therefore makes no request at all.

The poll sub-step (long polling, never a webhook, D-14):

1. `deleteWebhook` (`drop_pending_updates: false`) until it answers ok once per process, and
   again after a 409 conflict, so a stale webhook can never block `getUpdates`;
2. `getMe` at start and then every `BOT_REFRESH`, recorded through
   `telegram_service.record_bot_identity` in its own session (a rejected token, `hold`, clears
   the cached username, D-16); after an ok `getMe`, with that session closed, the command menu
   is published (Phase 10, D-12): `setMyCommands` for the default scope (the query commands
   of `bot_commands.COMMANDS` plus `stop`) and for `all_group_chats` (the query commands), in
   English; a failure is logged by its code only and never stops the poll (the next refresh
   publishes it again), and a refused token publishes nothing;
3. the stored offset is read in a session that is closed again (none after six idle days, A6);
4. with no session open, one `getUpdates` (`timeout` `POLL_TIMEOUT`, A5) for messages and
   `my_chat_member` updates; a 409 `conflict` (another poller or a webhook) changes nothing,
   is logged as a WARNING at most hourly and makes the next tick clear the webhook again;
5. one session applies the batch and stores the new offset (`telegram_service.apply_updates`)
   and commits: the bindings and the offset are one transaction (Pitfall 9);
6. after the commit, with no session open, the batch's query intents join the in-memory per-chat
   queue (`telegram_queries.admit`, D-18), and at most `MAX_REPLIES_PER_TICK` replies go out
   with `sendMessage`, best effort (their outcome is ignored), checking `stop` between them,
   inside `REPLY_BUDGET_SECONDS` (3 s): first the confirmations and the expired-link replies, then
   the help texts. They go out before the answers' session opens, so a slow session can never
   starve a bind or `/stop` confirmation (review WR-01);
7. then, only while the answers' session and another `REPLY_BUDGET_SECONDS` still fit before the
   deadline, the questions due now are taken from the queue (`take_due`: one per chat, none for
   a chat that got a reply in step 6, spaced per chat, at most `MAX_ANSWERS_PER_TICK`) and
   answered (`telegram_queries.compute`, Phase 10, ADR 0028) in one short session of their own
   that checks the time before each question and commits and closes before any send; then the
   answers go out (each a reply to the asking message, in its topic) inside their own
   `REPLY_BUDGET_SECONDS`. A question the tick runs out of time for goes back to its queue; one
   whose session failed or whose send was cut half-way is lost and counted for the drop line.
   This runs on every poll, also after a 409 or an empty batch, so a follow-up question waiting
   in its chat's queue is answered on a later tick even when nothing new arrives.

Process state (whether the webhook was cleared, when `getMe` last ran, when a conflict last
warned) lives in this module and is reset by a restart. `_clock` is the seam the tests pin.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

from ..core import bot_commands
from ..core.config import settings
from ..integrations.telegram_client import TelegramClient, TgResult
from ..services import telegram_service
from . import telegram_queries
from .scheduler import SessionFactory
from .telegram_outbox import fanout_step, send_step

log = logging.getLogger("tracker.worker")

# The long-poll wait of one `getUpdates` call in seconds (A5): short, so a tick stays short and
# SIGTERM stays prompt.
POLL_TIMEOUT = 1
# How often the cached bot identity is refreshed (D-16).
BOT_REFRESH = timedelta(days=1)
# Replies sent per tick at most (Pitfall 22: anyone can message the bot).
MAX_REPLIES_PER_TICK = 5
# Wall time the poll's replies of one tick may take together (core IN-05), and again the query
# answers (WR-01); the rest are dropped (an answer not sent goes back to its chat's queue).
REPLY_BUDGET_SECONDS = 3.0
# The updates the bot asks for.
ALLOWED_UPDATES = ["message", "my_chat_member"]

# A 409 from getUpdates (another poller, or a webhook) is logged as a WARNING at most this often,
# at INFO in between, so a second poller does not write a WARNING every tick (Pitfall 6).
CONFLICT_WARNING_EVERY = timedelta(hours=1)

# The menu's scopes (D-12): private chats (with `/stop`) and every group (the query commands).
MENU_SCOPES = ("default", "all_group_chats")
# The private chats' one menu entry that is not a query command; the deep-link `/start` stays off.
_STOP_ENTRY = {"command": "stop", "description": "Disconnect this chat"}

# Bot usernames are 5-32 characters of letters, digits and `_`; anything else is not cached.
_BOT_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{5,32}$")

# The clock for the step deadline and the getMe refresh; a seam for the tests.
_clock = time.monotonic

# Process state, reset by a restart.
_webhook_cleared = False
_getme_at: float | None = None
_conflict_warned_at: datetime | None = None


async def _sub_step(name: str, run: Callable[[], Awaitable[object]], *, deadline: float) -> None:
    """Run one sub-step unless the deadline already passed. There is no hard cut around the
    sub-step (outbox HI-01): a cancel could land inside a send or a commit. The deadline is
    cooperative instead: the poll cuts only its own network calls (no session open), the fan-out
    is one short transaction, and the sender claims only while a whole send still fits."""
    if deadline - _clock() <= 0:
        log.info("telegram: step deadline reached; %s waits for the next tick", name)
        return
    try:
        await run()
    except Exception as exc:
        # The class name only: the text or a traceback could name the request, and the token.
        log.warning("telegram %s failed: %s", name, type(exc).__name__)


async def _call_until(
    client: TelegramClient,
    deadline: float,
    method: str,
    payload: dict[str, object],
    **kwargs: float,
) -> TgResult | None:
    """One poll-side call cut off at `deadline`; None when no time was left or it was cut. Only
    for calls made with no session open whose loss costs nothing: `deleteWebhook`, `getMe`,
    `getUpdates` (the batch is fetched again) and the best-effort replies."""
    remaining = deadline - _clock()
    if remaining <= 0:
        return None
    try:
        async with asyncio.timeout(remaining):
            return await client.call(method, payload, **kwargs)
    except TimeoutError:
        return None


def _log_conflict(now: datetime) -> None:
    global _conflict_warned_at
    if _conflict_warned_at is None or now - _conflict_warned_at >= CONFLICT_WARNING_EVERY:
        _conflict_warned_at = now
        level = logging.WARNING
    else:
        level = logging.INFO
    log.log(level, "telegram: getUpdates conflict (another poller or a webhook)")


def _getme_due() -> bool:
    return _getme_at is None or _clock() - _getme_at >= BOT_REFRESH.total_seconds()


def _menu(scope: str) -> list[dict[str, str]]:
    """The `setMyCommands` list for `scope`, in the order of `bot_commands.COMMANDS`."""
    commands = [{"command": c.name, "description": c.description} for c in bot_commands.COMMANDS]
    return [*commands, dict(_STOP_ENTRY)] if scope == "default" else commands


async def _publish_menu(client: TelegramClient, *, deadline: float) -> None:
    """[no txn] Publish the command menu for every scope; best effort (D-12)."""
    for scope in MENU_SCOPES:
        got = await _call_until(
            client, deadline, "setMyCommands", {"commands": _menu(scope), "scope": {"type": scope}}
        )
        if got is None:
            return  # out of time: the next refresh publishes it
        if got.outcome != "ok":
            # The short code only, never Telegram's description or a URL.
            log.info("telegram: setMyCommands failed: %s", got.error)


async def _refresh_bot_identity(
    session_factory: SessionFactory, client: TelegramClient, *, now: datetime, deadline: float
) -> None:
    global _getme_at
    me = await _call_until(client, deadline, "getMe", {})
    if me is None:
        return  # out of time: try again next tick
    if me.outcome == "ok" and isinstance(me.result, dict):
        raw = me.result.get("username")
        username = raw if isinstance(raw, str) and _BOT_USERNAME_RE.fullmatch(raw) else None
        can_read_all = me.result.get("can_read_all_group_messages") is True
    elif me.outcome == "hold":
        # The token was refused: no deep links until it works again.
        log.warning("telegram: getMe refused the bot token (%s)", me.error)
        username, can_read_all = None, False
    else:
        return  # a transient failure: try again next tick
    async with session_factory() as db:
        await telegram_service.record_bot_identity(
            db, username=username, can_read_all=can_read_all, now=now
        )
        await db.commit()
    _getme_at = _clock()
    if me.outcome == "ok":
        await _publish_menu(client, deadline=deadline)


async def _poll(
    session_factory: SessionFactory,
    client: TelegramClient,
    *,
    now: datetime,
    stop: asyncio.Event,
    deadline: float,
) -> None:
    global _webhook_cleared
    if not _webhook_cleared:
        cleared = await _call_until(
            client, deadline, "deleteWebhook", {"drop_pending_updates": False}
        )
        _webhook_cleared = cleared is not None and cleared.outcome == "ok"
    if _getme_due():
        await _refresh_bot_identity(session_factory, client, now=now, deadline=deadline)
    if stop.is_set():
        return
    async with session_factory() as db:  # read the offset, then close the session
        offset = await telegram_service.poll_offset(db, now=now)
        await db.commit()
    payload: dict[str, object] = {"timeout": POLL_TIMEOUT, "allowed_updates": ALLOWED_UPDATES}
    if offset is not None:
        payload["offset"] = offset
    # [no txn] the long poll; a cut at the deadline only means the batch is fetched next tick
    got = await _call_until(client, deadline, "getUpdates", payload, read_timeout=POLL_TIMEOUT + 10)
    if got is None:
        return
    applied = telegram_service.ApplyResult(replies=[], intents=[])
    if got.outcome == "conflict":
        # Another poller or a webhook took the updates (F7, F26): bind nothing, keep the offset,
        # and clear the webhook again before the next poll (Pitfall 6). The questions already
        # waiting are still served below.
        _log_conflict(now)
        _webhook_cleared = False
    elif got.outcome == "ok" and isinstance(got.result, list) and got.result:
        async with session_factory() as db:  # [one txn] every binding and the new offset
            applied = await telegram_service.apply_updates(db, got.result, now=now)
            await db.commit()
    replies = applied.replies[:MAX_REPLIES_PER_TICK]
    # [no txn] this batch's questions join the per-chat queue (D-07, D-18)
    telegram_queries.admit(applied.intents)
    # [no txn] best-effort replies after the commit (D-14), confirmations first, then the help
    # texts, inside their own small budget (core IN-05). They go out BEFORE the answers' session
    # opens, so a slow session (a write lock, a week close) can never starve a bind or `/stop`
    # confirmation, which is never retried (WR-01).
    ordered = [
        *(r for r in replies if r.rank > telegram_service.RANK_HELP),
        *(r for r in replies if r.rank <= telegram_service.RANK_HELP),
    ]
    reply_deadline = min(deadline, _clock() + REPLY_BUDGET_SECONDS)
    for reply in ordered:
        if stop.is_set():
            break
        if await _call_until(client, reply_deadline, "sendMessage", reply.payload()) is None:
            break
    if not stop.is_set():
        await _answer_due(
            session_factory,
            client,
            busy={r.chat_id for r in replies},
            now=now,
            stop=stop,
            deadline=deadline,
        )
    telegram_queries.log_drops()


async def _answer_due(
    session_factory: SessionFactory,
    client: TelegramClient,
    *,
    busy: set[int],
    now: datetime,
    stop: asyncio.Event,
    deadline: float,
) -> None:
    """Answer the questions due now (ADR 0028): one per chat, none for a chat in `busy` (it got a
    poll reply this tick), spaced per chat, at most `MAX_ANSWERS_PER_TICK`. Taken only when the
    answers' session and their own `REPLY_BUDGET_SECONDS` both still fit before the step's
    deadline, otherwise they wait. A question the tick runs out of time for goes back to its
    queue (`telegram_queries.requeue`); one whose send was cut half-way may have arrived, so it
    is lost and counted (`telegram_queries.lose`), never sent twice."""
    if deadline - _clock() < telegram_queries.MIN_COMPUTE_ROOM_SECONDS + REPLY_BUDGET_SECONDS:
        return  # nothing is taken: the questions wait, not get lost
    due = telegram_queries.take_due(busy=busy, cap=telegram_queries.MAX_ANSWERS_PER_TICK)
    # [own txn, closed before any send] the answers, ready while their send budget is still free
    answers = await telegram_queries.compute(
        session_factory, due, now=now, deadline=deadline - REPLY_BUDGET_SECONDS
    )
    # [no txn] each a reply to the asking message, in its topic; best effort
    answer_deadline = min(deadline, _clock() + REPLY_BUDGET_SECONDS)
    for i, answer in enumerate(answers):
        if stop.is_set() or answer_deadline - _clock() <= 0:
            telegram_queries.requeue(a.chat_id for a in answers[i:])
            return
        if await _call_until(client, answer_deadline, "sendMessage", answer.payload()) is None:
            telegram_queries.lose(1)  # cut half-way: it may be in the chat, never sent twice
            telegram_queries.requeue(a.chat_id for a in answers[i + 1 :])
            return


async def telegram_step(
    session_factory: SessionFactory,
    *,
    client: TelegramClient | None,
    now: datetime,
    stop: asyncio.Event,
) -> None:
    """One tick of Telegram work: poll, fan-out, send; never raises for a Telegram failure
    (D-27). Without a client only the fan-out runs, and it only moves the watermark (D-26)."""
    deadline = _clock() + settings.TELEGRAM_STEP_DEADLINE_SECONDS
    if client is not None:
        await _sub_step(
            "poll",
            lambda: _poll(session_factory, client, now=now, stop=stop, deadline=deadline),
            deadline=deadline,
        )
    await _sub_step(
        "fanout",
        lambda: fanout_step(session_factory, now=now, enabled=client is not None),
        deadline=deadline,
    )
    if client is not None:
        await _sub_step(
            "send",
            lambda: send_step(
                session_factory, client=client, now=now, stop=stop, deadline=deadline
            ),
            deadline=deadline,
        )
