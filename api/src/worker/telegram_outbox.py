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

Before any claim, `recover_expired_leases` puts the rows of a worker that died mid-send back to
`pending` (A8). The outcomes (D-12, A7, A13, A25):

- `ok`, `permanent` (another 400; also `migrated`, which a private chat cannot be) and
  `forbidden` (403: the rows are `skipped` and the user unlinked, logged with the user id and
  the code only, no bell notice) are about this chat: the step goes on to the next chat;
- `throttled` (429) holds the whole outbox for `retry_after` seconds and `hold` (401/404, the
  token was refused) for `TOKEN_HOLD`, both in memory (`_hold_until`, A13: a restart costs one
  more answer, which re-arms it) with the attempt returned and the body kept; a rejected token
  is a WARNING at most once an hour (`TOKEN_WARNING_EVERY`), INFO in between;
- `retry`, `ambiguous` (a read timeout after the request went out: retried for DMs, a rare
  duplicate accepted) and `conflict` back off (30 s, 2 min, 10 min, 30 min, then `failed`).

Every outcome that describes Telegram ends the step: the next chats would only burn attempts.
At most `TELEGRAM_SENDS_PER_TICK` messages a tick; nothing is claimed once `stop` is set or the
step's deadline passed, and while `_hold_until` is in the future the step sends nothing.

Logs carry the user id and the short result code only, never a chat id, a body or the token.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from ..core.config import settings
from ..integrations.telegram_client import TIMEOUT_SECONDS, TelegramClient, TgResult
from ..integrations.telegram_format import digest
from ..services import telegram_outbox_service
from .scheduler import SessionFactory

log = logging.getLogger("tracker.worker")

# The whole-send cap: httpx's timeout applies to each phase on its own.
SEND_TIMEOUT_SECONDS = TIMEOUT_SECONDS
# How long a rejected bot token (401/404) holds the outbox (D-12, like the Resend `hold`).
TOKEN_HOLD = timedelta(minutes=5)
# A rejected token is a WARNING at most this often, INFO in between.
TOKEN_WARNING_EVERY = timedelta(hours=1)
# The outcomes that are about one chat only: the step goes on to the next chat.
_NEXT_CHAT = frozenset({"ok", "permanent", "migrated", "forbidden"})

# Process state (A13), reset by a restart: the provider-wide hold of a 429 or a 401, and when the
# rejected-token WARNING was last logged.
_hold_until: datetime | None = None
_token_warned_at: datetime | None = None


def _log_token_rejected(now: datetime, error: str) -> None:
    global _token_warned_at
    if _token_warned_at is None or now - _token_warned_at >= TOKEN_WARNING_EVERY:
        _token_warned_at = now
        level = logging.WARNING
    else:
        level = logging.INFO
    log.log(level, "telegram: bot token rejected (%s); DMs wait 5 minutes", error)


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

    global _hold_until
    async with session_factory() as db:  # rows of a worker that died mid-send (A8)
        recovered = await telegram_outbox_service.recover_expired_leases(db, now=now)
        await db.commit()
    if recovered:
        log.info("telegram: %s DM rows back from an expired lease", recovered)
    if _hold_until is not None and now < _hold_until:
        return 0  # a 429 or a rejected token holds the whole outbox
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
        outcome = result.outcome
        if outcome == "ok":
            sent += 1
            log.info("telegram: DM to user %s sent (%s rows)", claim.user_id, len(claim.row_ids))
            continue
        if outcome == "throttled":
            wait = result.retry_after or telegram_outbox_service.THROTTLE_WAIT_SECONDS
            _hold_until = now + timedelta(seconds=max(wait, 1))
            log.info("telegram: throttled (%s); the outbox waits %s s", result.error, wait)
            break
        if outcome == "hold":
            _hold_until = now + TOKEN_HOLD
            _log_token_rejected(now, result.error)
            break
        if outcome == "forbidden":
            log.warning(
                "telegram: DM to user %s refused (%s): the user is unlinked",
                claim.user_id,
                result.error,
            )
            continue
        log.warning(
            "telegram: DM to user %s not sent: %s (%s)", claim.user_id, result.error, outcome
        )
        if outcome not in _NEXT_CHAT:
            break  # Telegram's state, not this message's: the next chats would only burn attempts
    return sent
