"""The outbox drain (D-13, D-14 with A4-A6): the worker step right after the inbox.

A sibling of `inbox.drain_once`, with a network call between two short transactions like the
network runners (RESEARCH Pattern 7, CLAUDE.md "no network call inside a transaction"):

1. session 1 picks the next due row (`email_service.next_due`: sign-in links first, then the
   oldest). An expired row is failed (`expired`) and never sent; once `EMAIL_SEND_DAILY_BUDGET`
   rows went out in the last 24 h the drain stops (one WARNING per tick), and once that budget
   minus `EMAIL_LOGIN_LINK_RESERVE` went out only sign-in links are sent. Otherwise it claims
   the row with a lease (`attempts + 1`, `next_attempt_at = now + CLAIM_LEASE`), takes a plain
   snapshot and commits;
2. with no session open, the message goes to Resend (`client.send`), or for the `console`
   backend to the log;
3. session 2 records the result (`email_service.record_result`) and commits.

Only `sent` and `permanent` (a fault of this message) go on to the next row. Every other
outcome describes the provider and ends the tick (HI-01, WR-03): `hold` (the key or the sender
domain was refused: the row keeps its body and its attempt, one WARNING), `throttled` (Resend's
rate limit: the attempt is returned), `quota`, and `retry` (5xx, timeout, transport).

At most `budget` (5) sends per tick, each cut off after 10 s as a whole (`asyncio.timeout`), and
no new row is claimed once the step ran `OUTBOX_STEP_DEADLINE_SECONDS` (20 s), so the 60 s
heartbeat never goes stale (WR-02). Backend `disabled` sends nothing: rows wait until a key is configured. Expired pending
rows are failed (bodies NULL) at the start of every drain, whatever the backend (WR-01).

Logs carry the row id and the result code only, never an address, a body or a key. The one
exception is the `console` backend, which exists to print the message in development (and which
production refuses to start with, A10).
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta

from ..core.config import settings
from ..integrations.resend_client import (
    TIMEOUT_SECONDS,
    OutboundMessage,
    ResendClient,
    SendResult,
)
from ..services import email_service
from .scheduler import SessionFactory

log = logging.getLogger("tracker.worker")

OUTBOX_BATCH = 5
# The whole-send cap (WR-02): httpx's timeout applies to each phase (connect, write, read, pool)
# on its own, so one send could take several times that.
SEND_TIMEOUT_SECONDS = TIMEOUT_SECONDS
# The clock for the step deadline; a seam for the tests.
_clock = time.monotonic


# When the budget WARNING was last logged (IN-04): once an hour at most, INFO in between, so a
# spent budget does not write a WARNING every 5 s tick for up to a day.
BUDGET_WARNING_EVERY = timedelta(hours=1)
_budget_warned_at: datetime | None = None


def _log_budget_spent(now: datetime) -> None:
    global _budget_warned_at
    if _budget_warned_at is None or now - _budget_warned_at >= BUDGET_WARNING_EVERY:
        _budget_warned_at = now
        level = logging.WARNING
    else:
        level = logging.INFO
    log.log(
        level,
        "outbox: the daily send budget (%s) is used up; mail waits",
        settings.EMAIL_SEND_DAILY_BUDGET,
    )


# When the sign-in reserve was last logged: once an hour at most, so held confirmation mail does
# not write a line every 5 s tick.
_reserve_logged_at: datetime | None = None


def _log_reserve_held(now: datetime) -> None:
    global _reserve_logged_at
    if _reserve_logged_at is not None and now - _reserve_logged_at < BUDGET_WARNING_EVERY:
        return
    _reserve_logged_at = now
    log.info(
        "outbox: the last %s sends of the daily budget are kept for sign-in links; other mail waits",
        settings.EMAIL_LOGIN_LINK_RESERVE,
    )


def console_send(msg: OutboundMessage) -> SendResult:
    log.info("outbox: console send of row %s to %s\n%s", msg.id, msg.to_email, msg.body_text)
    return SendResult("sent", "console", "")


async def drain_outbox(
    session_factory: SessionFactory,
    *,
    client: ResendClient | None,
    now: datetime,
    stop: asyncio.Event,
    budget: int = OUTBOX_BATCH,
) -> int:
    """Send up to `budget` due messages; returns how many were sent."""
    # WR-01: expiry first and whatever the backend, so a box without a key does not keep dead
    # links (and their bodies) pending forever.
    async with session_factory() as db:
        expired = await email_service.expire_pending(db, now=now)
        await db.commit()
    if expired:
        log.info("outbox: %s pending rows expired before they were sent", expired)
    backend = settings.email_backend
    if backend == "disabled":
        return 0
    if backend == "resend" and client is None:
        return 0  # no client to send with: the rows wait, like `disabled`
    sent = 0
    deadline = _clock() + settings.OUTBOX_STEP_DEADLINE_SECONDS
    for _ in range(budget):
        if stop.is_set():
            break
        if _clock() >= deadline:
            # WR-02: what is left waits for the next tick; the heartbeat comes first.
            log.info("outbox: step deadline reached; the rest waits for the next tick")
            break
        async with session_factory() as db:  # [txn 1] claim with a lease
            row = await email_service.next_due(db, now=now)
            if row is None:
                await db.rollback()
                break
            if row.expires_at is not None and row.expires_at <= now:
                row_id = row.id
                email_service.fail_expired(row, now=now)
                await db.commit()
                log.info("outbox: row %s expired before it was sent", row_id)
                continue
            if row.attempts >= email_service.MAX_ATTEMPTS:
                # Only after crashes between claim and record: the lease ran out every time.
                row_id = row.id
                email_service.fail(row, error="too_many_attempts", now=now)
                await db.commit()
                log.warning("outbox: row %s failed: too_many_attempts", row_id)
                continue
            sent_24h = await email_service.sent_in_last_24h(db, now=now)
            if sent_24h >= settings.EMAIL_SEND_DAILY_BUDGET:
                await db.rollback()
                _log_budget_spent(now)
                break
            if (
                row.kind != "login_link"
                and sent_24h >= settings.EMAIL_SEND_DAILY_BUDGET - settings.EMAIL_LOGIN_LINK_RESERVE
            ):
                # WR-01 (round 2): the rest of the day's budget is kept for sign-in links.
                # `next_due` hands out every due `login_link` first, so none is waiting behind
                # this row: the other kinds wait for the window to move.
                await db.rollback()
                _log_reserve_held(now)
                break
            row.attempts += 1
            row.next_attempt_at = now + email_service.CLAIM_LEASE
            msg = email_service.snapshot(row)
            await db.commit()
        # [no txn] the network call
        if client is not None and backend == "resend":
            try:
                async with asyncio.timeout(SEND_TIMEOUT_SECONDS):
                    result = await client.send(msg)
            except TimeoutError:
                result = SendResult("retry", None, "timeout")
            except Exception as exc:  # never let one message stop the drain
                result = SendResult("retry", None, type(exc).__name__)
        else:
            result = console_send(msg)
        async with session_factory() as db:  # [txn 2] record
            await email_service.record_result(db, row_id=msg.id, result=result, now=now)
            await db.commit()
        if result.outcome == "sent":
            sent += 1
            log.info("outbox: row %s sent", msg.id)
            continue
        if result.outcome == "hold":
            # HI-01: every other row would get the same answer. One WARNING, then stop the tick.
            log.warning(
                "outbox: Resend refused the key or the sender domain (%s); mail waits until "
                "the setup is fixed",
                result.error,
            )
            break
        log.warning("outbox: row %s not sent: %s (%s)", msg.id, result.error, result.outcome)
        if result.outcome != "permanent":
            # WR-03: a retry (5xx, timeout, transport), the rate limit or the quota describes the
            # provider, not this message: the next rows would only burn attempts. Stop the tick.
            break
    return sent
