"""The worker loop (D-02, D-03): one asyncio loop, one tick every `WORKER_TICK_SECONDS`.

A tick runs its steps in order, each in try/except so a failure is logged and never stops the
loop: (1) the GitHub inbox drain (`inbox.drain_once`, up to `INBOX_BATCH` deliveries, one
transaction each), first so a pushed PR moves its tickets within one tick; (2) the mail outbox
(`outbox.drain_outbox`, up to 5 sends, each claimed and recorded in its own short transaction
with the Resend call between them, D-13); (3) `cycle_service.ensure_current` in its own short
transaction, so a due week closes even when nobody opens the app; (4) the due scheduled jobs
(`scheduler.run_due`, which also writes the heartbeat while a long network job runs). Then it
writes the heartbeat, outside any session.

`main` opens one `GitHubClient.maybe(settings)` for the life of the process (None without
`GITHUB_TOKEN`, so the GitHub jobs are never due) and one `ResendClient.maybe(settings)` (None
without `RESEND_API_KEY`, so the outbox waits unless the backend is `console`), and hands both to
every tick. Every unit of work opens a fresh session; no session or ORM
object outlives its unit (RESEARCH Pitfall 7: `expire_on_commit=False` would keep stale rows).

SIGTERM / SIGINT set `stop`: the current unit finishes, the remaining steps are skipped, and the
process exits 0. Nothing here runs inside the FastAPI lifespan (D-01).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import signal
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from ..core.config import settings
from ..core.db import SessionLocal, engine
from ..integrations.github_client import GitHubClient
from ..integrations.resend_client import ResendClient
from ..services import cycle_service
from . import health, inbox, outbox, scheduler
from .scheduler import SessionFactory

log = logging.getLogger("tracker.worker")

# Deliveries drained per tick; the rest wait for the next tick (a few seconds later).
INBOX_BATCH = 50


@dataclass
class TickResult:
    ok: bool


async def _ensure_cycle(session_factory: SessionFactory, now: datetime) -> None:
    async with session_factory() as db:
        await cycle_service.ensure_current(db, now)
        await db.commit()


def _keepalive() -> None:
    """The heartbeat during a long scheduled job: the loop is alive and working."""
    health.write_heartbeat(settings.WORKER_HEARTBEAT_PATH, ok=True)


async def tick(
    *,
    now: datetime,
    session_factory: SessionFactory,
    client: Any = None,
    stop: asyncio.Event,
    mailer: ResendClient | None = None,
) -> TickResult:
    ok = True
    steps: list[tuple[str, Callable[[], Awaitable[object]]]] = [
        (
            "inbox",
            lambda: inbox.drain_once(session_factory, limit=INBOX_BATCH, stop=stop, now=now),
        ),
        (
            "outbox",
            lambda: outbox.drain_outbox(session_factory, client=mailer, now=now, stop=stop),
        ),
        ("cycle", lambda: _ensure_cycle(session_factory, now)),
        (
            "jobs",
            lambda: scheduler.run_due(
                session_factory, now=now, client=client, stop=stop, keepalive=_keepalive
            ),
        ),
    ]
    for name, step in steps:
        if stop.is_set():
            break
        try:
            await step()
        except Exception:
            ok = False
            log.exception("worker step %s failed", name)
    try:
        health.write_heartbeat(settings.WORKER_HEARTBEAT_PATH, ok=ok)
    except OSError:
        ok = False
        log.exception("could not write the heartbeat")
    return TickResult(ok=ok)


async def run_forever(
    stop: asyncio.Event,
    *,
    session_factory: SessionFactory = SessionLocal,
    client: Any = None,
    mailer: ResendClient | None = None,
) -> None:
    while not stop.is_set():
        await tick(
            now=datetime.now(UTC),
            session_factory=session_factory,
            client=client,
            stop=stop,
            mailer=mailer,
        )
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=settings.WORKER_TICK_SECONDS)


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    stop = asyncio.Event()
    running = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        running.add_signal_handler(sig, stop.set)
    log.info("worker started, tick every %s s", settings.WORKER_TICK_SECONDS)
    try:
        async with GitHubClient.maybe(settings) as gh, ResendClient.maybe(settings) as mailer:
            if gh is None:
                log.info("no GITHUB_TOKEN: the GitHub reconcile and delivery sweep are off")
            # The backend name only, never the key.
            log.info("email backend: %s", settings.email_backend)
            await run_forever(stop, client=gh, mailer=mailer)
    finally:
        await engine.dispose()
    log.info("worker stopped")
