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
   as a whole (a cut is `ambiguous`: the request has usually been written by then);
3. session 2 records the outcome (`record_dm`) and commits.

Before any claim, `recover_expired_leases` puts the DM rows of a worker that died mid-send back to
`pending`, and fails such a team part as `unknown_outcome` (A8). The outcomes (D-12, A7, A13, A25):

- `ok`, `permanent` (another 400; also `migrated`, which a private chat cannot be) and
  `forbidden` (403: the rows are `skipped` and the user unlinked, logged with the user id and
  the code only, no bell notice) are about this chat: the step goes on to the next chat;
- `throttled` (429) holds the whole outbox for `retry_after` seconds and `hold` (401/404, the
  token was refused) for `TOKEN_HOLD`, both in memory (`_hold_until`, A13: a restart costs one
  more answer, which re-arms it) with the attempt returned and the body kept; a rejected token
  is a WARNING at most once an hour (`TOKEN_WARNING_EVERY`), INFO in between;
- `retry`, `ambiguous` (a read timeout after the request went out: retried for DMs, a rare
  duplicate accepted) and `conflict` back off (30 s, 2 min, 10 min, 30 min, then `failed`).

Each unit first tries a team report part (`claim_next_team_part`: one posting at a time, the next
part in order, at least `TEAM_PART_GAP` after the last one, to the team chat and topic the state
names at the claim, and only for the binding generation the part was confirmed for; never held
by quiet hours, D-10, D-11, outbox HI-02, WR-02), then a DM chat. A part is sent alone, with
`message_thread_id` when the team chat is a forum topic, and recorded by `record_team_part`.

Every outcome that describes Telegram ends the step: the next chats would only burn attempts.
At most `TELEGRAM_SENDS_PER_TICK` messages a tick; nothing is claimed once `stop` is set or when
less than a whole send (`SEND_TIMEOUT_SECONDS`) is left before the step's deadline, so a claimed
unit always gets its send and its record (outbox HI-01). That cooperative deadline, and the
lease recovery for a worker that died, are what keep a claimed row from staying `sending`:
nothing cancels the step today (no `asyncio.timeout` wraps it, SIGTERM only sets `stop`). The
record also runs under `asyncio.shield`, as defense in depth against a future hard cut of the
step (R2-IN-04); it would not hold through an `asyncio.run` shutdown, which cancels every task.
While `_hold_until` is in the future the step sends nothing. Claims, records, leases and
`sent_at` use the real time (`_wall`, never before the tick's `now`; outbox WR-06).

Logs carry the user id and the short result code only, never a chat id, a body or the token.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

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
# The outcomes of a team part after which the step goes on: about this posting or this chat
# (`migrated` sends the part again at once, to the new chat id).
_NEXT_TEAM_UNIT = frozenset({"ok", "permanent", "migrated", "forbidden", "ambiguous"})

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


def _team_message(part: telegram_outbox_service.TeamPartClaim) -> dict[str, object]:
    message: dict[str, object] = {
        "chat_id": part.chat_id,
        "text": part.body,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
    }
    if part.thread_id is not None:
        message["message_thread_id"] = part.thread_id
    return message


async def _send(client: TelegramClient, message: dict[str, object]) -> TgResult:
    """One `sendMessage`, cut off after `SEND_TIMEOUT_SECONDS` as a whole. httpx's own timeout
    applies to each phase on its own, so by the time the whole-call cut fires the request has
    usually been written: the cut is `ambiguous` (outbox WR-01: a team part fails
    `unknown_outcome` instead of going out twice; a DM is retried once). Any other exception
    (the client never raises, this is the last guard) is `ambiguous` too, carrying the class
    name only."""
    try:
        async with asyncio.timeout(SEND_TIMEOUT_SECONDS):
            return await client.call("sendMessage", message)
    except TimeoutError:
        return TgResult("ambiguous", "timeout")
    except Exception as exc:  # never let one message stop the step; the class name only
        log.warning("telegram: sendMessage raised %s", type(exc).__name__)
        return TgResult("ambiguous", "client")


async def _render_and_send(
    client: TelegramClient, claim: telegram_outbox_service.DmClaim
) -> TgResult:
    """Build the digest and send it. The digest is built inside the guard (R2-IN-07): a claimed
    unit always gets a result, so a render that raises fails these rows `render` (logged with
    the user id and the exception class only) instead of leaving them `sending` until the
    lease runs out and claiming them again every tick."""
    if not claim.bodies:
        return TgResult("permanent", "empty")
    try:
        message = _message(claim)
    except Exception as exc:  # the class name only, never a body
        log.warning("telegram: DM to user %s not rendered: %s", claim.user_id, type(exc).__name__)
        return TgResult("permanent", "render")
    return await _send(client, message)


def _wall(now: datetime) -> datetime:
    """The real time, never before the tick's `now` (outbox WR-06): the tick's `now` is taken
    before the inbox and the mail outbox ran, which can be 30 s earlier. `sent_at`, the lease,
    the backoff and the interval checks use this, so "one DM a minute" is a real minute."""
    return max(now, datetime.now(UTC))


async def _record_team(
    session_factory: SessionFactory,
    part: telegram_outbox_service.TeamPartClaim,
    result: TgResult,
    *,
    now: datetime,
) -> None:
    async with session_factory() as db:  # [txn 2] record
        await telegram_outbox_service.record_team_part(db, part, result, now=_wall(now))
        await db.commit()


async def _record_dm(
    session_factory: SessionFactory,
    claim: telegram_outbox_service.DmClaim,
    result: TgResult,
    *,
    now: datetime,
) -> None:
    async with session_factory() as db:  # [txn 2] record
        await telegram_outbox_service.record_dm(db, claim, result, now=_wall(now))
        await db.commit()


def _hold(result: TgResult, now: datetime) -> bool:
    """Arm the provider-wide hold for a 429 or a rejected token; True when the step must end."""
    global _hold_until
    if result.outcome == "throttled":
        wait = result.retry_after or telegram_outbox_service.THROTTLE_WAIT_SECONDS
        _hold_until = now + timedelta(seconds=max(wait, 1))
        log.info("telegram: throttled (%s); the outbox waits %s s", result.error, wait)
        return True
    if result.outcome == "hold":
        _hold_until = now + TOKEN_HOLD
        _log_token_rejected(now, result.error)
        return True
    return False


async def send_step(
    session_factory: SessionFactory,
    *,
    client: TelegramClient,
    now: datetime,
    stop: asyncio.Event,
    deadline: float,
) -> int:
    """Send up to `TELEGRAM_SENDS_PER_TICK` digests; returns how many went out. `deadline` is on
    the clock of `worker.telegram` (`_clock`), the step's shared budget. A unit is claimed only
    while a whole send (`SEND_TIMEOUT_SECONDS`) still fits before the deadline, so the step never
    leaves a claimed row `sending` (outbox HI-01); a worker that dies mid-send leaves it to the
    lease recovery. The record is shielded only as defense in depth (R2-IN-04)."""
    from . import telegram as tg_worker  # the shared clock seam; imported late (it imports us)

    async with session_factory() as db:  # rows of a worker that died mid-send (A8)
        recovered = await telegram_outbox_service.recover_expired_leases(db, now=_wall(now))
        await db.commit()
    if recovered:
        log.info("telegram: %s rows recovered from an expired lease", recovered)
    if _hold_until is not None and _wall(now) < _hold_until:
        return 0  # a 429 or a rejected token holds the whole outbox
    sent = 0
    for _ in range(settings.TELEGRAM_SENDS_PER_TICK):
        if stop.is_set():
            break
        if deadline - tg_worker._clock() < SEND_TIMEOUT_SECONDS:
            log.info("telegram: step deadline reached; messages wait for the next tick")
            break
        async with session_factory() as db:  # [txn 1] a team report part first (D-10)
            part = await telegram_outbox_service.claim_next_team_part(db, now=_wall(now))
            await db.commit()
        if part is not None:
            result = await _send(client, _team_message(part))  # [no txn]
            await asyncio.shield(_record_team(session_factory, part, result, now=now))
            outcome = result.outcome
            if outcome == "ok":
                sent += 1
                log.info("telegram: team report part %s/%s sent", part.part, part.parts)
                continue
            if _hold(result, _wall(now)):
                break
            log.warning(
                "telegram: team report part %s/%s not sent: %s (%s)",
                part.part,
                part.parts,
                result.error,
                outcome,
            )
            if outcome not in _NEXT_TEAM_UNIT:
                break
            continue
        async with session_factory() as db:  # [txn 1] claim with a lease
            claim = await telegram_outbox_service.claim_next_dm(db, now=_wall(now))
            await db.commit()
        if claim is None:
            break
        result = await _render_and_send(client, claim)  # [no txn] the network call
        await asyncio.shield(_record_dm(session_factory, claim, result, now=now))
        outcome = result.outcome
        if outcome == "ok":
            sent += 1
            log.info("telegram: DM to user %s sent (%s rows)", claim.user_id, len(claim.row_ids))
            continue
        if _hold(result, _wall(now)):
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
