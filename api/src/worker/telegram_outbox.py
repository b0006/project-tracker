"""The Telegram fan-out and DM sender (Phase 6, TG-02, TG-04; D-05, D-09, D-10): two sub-steps of
`telegram.telegram_step`, after the poll.

`fanout_step`: one short session runs `telegram_outbox_service.fanout` (the notices above the
watermark become `dm` rows; without a client it only moves the watermark, D-26) and commits.

`send_step`, a sibling of `outbox.drain_outbox` with the network call between two short
transactions (CLAUDE.md "no network call inside a transaction"):

1. session 1 claims the due `dm` rows of the next chat (`claim_next_dm`: the user with the
   oldest due row, re-checked; their rows `sending` under a lease with `attempts + 1`), takes a
   plain snapshot and commits;
2. with no session open, the rows go out as one digest (`telegram_format.digest`, D-10, A12):
   `sendMessage` with `parse_mode` HTML and link previews off, cut off after `TIMEOUT_SECONDS`
   as a whole (a cut is a `retry`);
3. session 2 records the outcome (`record_dm`) and commits.

Only `ok` and `permanent` (a fault of this message) go on to the next chat; every other outcome
describes Telegram and ends the step. At most `TELEGRAM_SENDS_PER_TICK` messages a tick, nothing
is claimed once `stop` is set or the step's deadline passed. The outcome-specific branches of
D-12 (429, 403, 401, crashed leases) are 06-09's.

Logs carry the user id and the short result code only, never a chat id, a body or the token.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from ..core.config import settings
from ..integrations.telegram_client import TIMEOUT_SECONDS, TelegramClient, TgResult
from ..integrations.telegram_format import digest
from ..services import telegram_outbox_service
from .scheduler import SessionFactory

log = logging.getLogger("tracker.worker")

# The whole-send cap: httpx's timeout applies to each phase on its own.
SEND_TIMEOUT_SECONDS = TIMEOUT_SECONDS


async def fanout_step(session_factory: SessionFactory, *, now: datetime, enabled: bool) -> int:
    """Fan the new bell notices out to `dm` rows in one transaction; returns the rows written."""
    async with session_factory() as db:
        written = await telegram_outbox_service.fanout(db, now=now, enabled=enabled)
        await db.commit()
    if written:
        log.info("telegram: %s new DMs queued", written)
    return written


def _message(claim: telegram_outbox_service.DmClaim) -> dict[str, object]:
    return {
        "chat_id": claim.chat_id,
        "text": digest(
            list(claim.bodies),
            base_url=settings.PUBLIC_UI_URL,
            budget=settings.TELEGRAM_TEXT_BUDGET,
        ),
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
    }


async def send_step(
    session_factory: SessionFactory,
    *,
    client: TelegramClient,
    now: datetime,
    stop: asyncio.Event,
    deadline: float,
) -> int:
    """Send up to `TELEGRAM_SENDS_PER_TICK` digests; returns how many went out. `deadline` is on
    the clock of `worker.telegram` (`_clock`), the step's shared budget."""
    from . import telegram as tg_worker  # the shared clock seam; imported late (it imports us)

    sent = 0
    for _ in range(settings.TELEGRAM_SENDS_PER_TICK):
        if stop.is_set():
            break
        if tg_worker._clock() >= deadline:
            log.info("telegram: step deadline reached; DMs wait for the next tick")
            break
        async with session_factory() as db:  # [txn 1] claim with a lease
            claim = await telegram_outbox_service.claim_next_dm(db, now=now)
            await db.commit()
        if claim is None:
            break
        if not claim.bodies:
            result = TgResult("permanent", "empty")
        else:
            # [no txn] the network call
            try:
                async with asyncio.timeout(SEND_TIMEOUT_SECONDS):
                    result = await client.call("sendMessage", _message(claim))
            except TimeoutError:
                result = TgResult("retry", "timeout")
            except Exception as exc:  # never let one chat stop the step; the class name only
                result = TgResult("retry", type(exc).__name__[:64])
        async with session_factory() as db:  # [txn 2] record
            await telegram_outbox_service.record_dm(db, claim, result, now=now)
            await db.commit()
        if result.outcome == "ok":
            sent += 1
            log.info("telegram: DM to user %s sent (%s rows)", claim.user_id, len(claim.row_ids))
            continue
        log.warning(
            "telegram: DM to user %s not sent: %s (%s)",
            claim.user_id,
            result.error,
            result.outcome,
        )
        if result.outcome != "permanent":
            break  # Telegram's state, not this message's: the next chats would only burn attempts
    return sent
