"""The inbox drain (D-09): the first step of every worker tick.

One delivery is one unit of work in its own fresh session and transaction (RESEARCH Pattern 2,
Pitfall 7): `github_service.next_pending` picks the row, `process_delivery` applies it, and the
commit publishes the row's `done` together with every link and ticket move it caused. Any
exception rolls the unit back and a second, separate session records the failed attempt
(`record_failure`): after `MAX_DELIVERY_ATTEMPTS` the row ends `failed`. Rows are ordered by
attempts, then id, and each row is tried at most once per call, so a poison delivery never
blocks the ones behind it.

Logs carry only the row id, the delivery id, the event and a sanitised one-line error; never a
payload, a signature or a header value. The stored error follows the same rule.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from pydantic import ValidationError
from sqlalchemy.exc import StatementError

from ..services import github_service
from .scheduler import SessionFactory

log = logging.getLogger("tracker.worker")

MAX_DELIVERY_ATTEMPTS = 5
ERROR_MAX_CHARS = 500


def describe_error(exc: BaseException) -> str:
    """A single-line description of `exc` of at most `ERROR_MAX_CHARS` characters that carries no
    payload text: validation errors keep only field paths and error types, database errors only
    the driver message (never the SQL parameters)."""
    if isinstance(exc, ValidationError):
        parts = [
            f"{'.'.join(str(p) for p in e['loc'])}: {e['type']}"
            for e in exc.errors(include_url=False, include_context=False, include_input=False)
        ]
        detail = f"{exc.error_count()} validation error(s): " + "; ".join(parts)
    elif isinstance(exc, StatementError):
        detail = str(exc.orig) if exc.orig is not None else ""
    else:
        detail = str(exc)
    text = f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__
    text = "".join(c if c.isprintable() else " " for c in text)
    return " ".join(text.split())[:ERROR_MAX_CHARS]


async def drain_once(
    session_factory: SessionFactory, *, limit: int, stop: asyncio.Event, now: datetime
) -> int:
    """Process up to `limit` pending deliveries; returns how many were applied."""
    applied = 0
    tried: set[int] = set()
    for _ in range(limit):
        if stop.is_set():
            break
        error: str | None = None
        async with session_factory() as db:
            row = await github_service.next_pending(
                db, max_attempts=MAX_DELIVERY_ATTEMPTS, skip_ids=tried
            )
            if row is None:
                await db.rollback()
                break
            row_id, delivery_id, event = row.id, row.delivery_id, row.event
            tried.add(row_id)
            try:
                await github_service.process_delivery(db, row, now=now)
                await db.commit()
                applied += 1
            except Exception as exc:  # one bad delivery never stops the drain
                await db.rollback()
                error = describe_error(exc)
        if error is not None:
            # A separate session, after the first one is closed (never nested: BEGIN IMMEDIATE).
            log.warning("delivery %s (%s, %s) failed: %s", row_id, delivery_id, event, error)
            async with session_factory() as db:
                await github_service.record_failure(
                    db, row_id, error, max_attempts=MAX_DELIVERY_ATTEMPTS
                )
                await db.commit()
    return applied
