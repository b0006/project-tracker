"""Scheduled jobs (D-04, D-05): the registry, when each job is due, and the `scheduled_runs` claim.

A DB job claims its period and does its work in ONE transaction: `INSERT … ON CONFLICT(job,
period_key) DO NOTHING RETURNING id` writes the row as `done` with `attempts = 1`, the job runs in
the same session, and the commit publishes both. A second run in the same period, a restart or a
second worker finds the row and skips. Because claim and work commit together, a crash never
leaves a stuck `running` row.

A failing run is rolled back (its drafts and reminders vanish with the claim) and recorded in a
new transaction as `failed` with `attempts + 1` and a truncated error. A `failed` row is
re-claimed no sooner than `RETRY_AFTER` later and only while `attempts < MAX_ATTEMPTS`, so a
broken job runs at most three times per period.

Jobs: `friday_drafts` (period = cycle key) and `prune` (period = `TEAM_TZ` date).

Catch-up: `friday_drafts` is due for the active cycle from its Friday 15:00 `TEAM_TZ` and for
the previous week's cycle (an existing row, never created), so a worker that was down on Friday
runs the job once on Monday. Older weeks are never caught up.

Only UTC instants are bound in WHERE clauses; `now` always comes from the caller.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Any, Literal

from sqlalchemy import update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..core.cycle_calendar import first_last_day, parse_cycle_key, prev_week
from ..models import Cycle, ScheduledRun
from ..services import cycle_service
from . import jobs

log = logging.getLogger("tracker.worker")

MAX_ATTEMPTS = 3
RETRY_AFTER = timedelta(seconds=60)
ERROR_MAX_CHARS = 500
# Friday 15:00 in TEAM_TZ (12:00 UTC for Moscow); zoneinfo does the conversion anyway.
FRIDAY_DUE_LOCAL = time(15, 0)

SessionFactory = async_sessionmaker[AsyncSession]


@dataclass(frozen=True)
class Job:
    """A registered job. `periods(db, now)` returns the period keys that are due at `now`;
    `run(db, *, period_key, now)` does the work for one of them and only flushes."""

    name: str
    kind: Literal["db", "network"]
    run: Callable[..., Awaitable[None]]
    periods: Callable[[AsyncSession, datetime], Awaitable[list[str]]]


@dataclass(frozen=True)
class RunOutcome:
    job: str
    period_key: str
    status: Literal["done", "failed"]
    error: str | None = None


# ── Due rules ────────────────────────────────────────────────────────────────


def friday_due_at(cycle: Cycle) -> datetime:
    """Friday 15:00 `TEAM_TZ` of the cycle's ISO week, as an aware UTC instant."""
    _monday, friday = first_last_day(cycle.iso_year, cycle.iso_week)
    local = datetime.combine(friday, FRIDAY_DUE_LOCAL, tzinfo=cycle_service._tz())
    return local.astimezone(UTC)


async def friday_periods(db: AsyncSession, now: datetime) -> list[Cycle]:
    """The cycles `friday_drafts` is due for at `now`: the previous week's cycle (when its row
    exists) and the active one, each only once its Friday 15:00 has passed. Older weeks never."""
    active = await cycle_service.ensure_current(db, now)
    previous = await cycle_service._find(db, *prev_week(active.iso_year, active.iso_week))
    # After a lead's early close the "previous" week can still be this calendar week, so the due
    # time is checked for both.
    return [c for c in (previous, active) if c is not None and now >= friday_due_at(c)]


async def _friday_period_keys(db: AsyncSession, now: datetime) -> list[str]:
    return [cycle.key for cycle in await friday_periods(db, now)]


async def _run_friday(db: AsyncSession, *, period_key: str, now: datetime) -> None:
    cycle = await cycle_service._find(db, *parse_cycle_key(period_key))
    if cycle is None:  # the period came from an existing row; defensive only
        raise LookupError(f"cycle {period_key} not found")
    await jobs.friday_drafts(db, cycle=cycle, now=now)


async def _today_key(_db: AsyncSession, now: datetime) -> list[str]:
    """One period per `TEAM_TZ` day (`2026-11-13`), due at any time of that day."""
    return [now.astimezone(cycle_service._tz()).date().isoformat()]


async def _run_prune(db: AsyncSession, *, period_key: str, now: datetime) -> None:
    await jobs.prune(db, now=now)


JOBS: dict[str, Job] = {
    "friday_drafts": Job(
        name="friday_drafts", kind="db", run=_run_friday, periods=_friday_period_keys
    ),
    "prune": Job(name="prune", kind="db", run=_run_prune, periods=_today_key),
}


# ── Claim, finish, fail ──────────────────────────────────────────────────────


async def _claim(db: AsyncSession, job: str, period_key: str, now: datetime) -> bool:
    """Claim (job, period) in the open transaction. True when this run owns it."""
    fresh = (
        sqlite_insert(ScheduledRun)
        .values(
            job=job,
            period_key=period_key,
            status="done",
            attempts=1,
            started_at=now,
            finished_at=now,
        )
        .on_conflict_do_nothing(index_elements=["job", "period_key"])
        .returning(ScheduledRun.id)
    )
    if (await db.execute(fresh)).scalar_one_or_none() is not None:
        return True
    retry = (
        update(ScheduledRun)
        .where(
            ScheduledRun.job == job,
            ScheduledRun.period_key == period_key,
            ScheduledRun.status == "failed",
            ScheduledRun.attempts < MAX_ATTEMPTS,
            ScheduledRun.finished_at <= now - RETRY_AFTER,
        )
        .values(
            status="done",
            attempts=ScheduledRun.attempts + 1,
            error=None,
            started_at=now,
            finished_at=now,
        )
        .returning(ScheduledRun.id)
        .execution_options(synchronize_session=False)
    )
    return (await db.execute(retry)).scalar_one_or_none() is not None


async def _record_failure(
    db: AsyncSession, job: str, period_key: str, now: datetime, error: str
) -> None:
    """Upsert the row as `failed` with one more attempt (a `done` row is never overwritten)."""
    stmt = sqlite_insert(ScheduledRun).values(
        job=job,
        period_key=period_key,
        status="failed",
        attempts=1,
        started_at=now,
        finished_at=now,
        error=error,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["job", "period_key"],
        set_={
            "status": "failed",
            "attempts": ScheduledRun.attempts + 1,
            "error": stmt.excluded.error,
            "finished_at": stmt.excluded.finished_at,
        },
        where=ScheduledRun.status != "done",
    )
    await db.execute(stmt)


async def _run_db_job(
    session_factory: SessionFactory, job: Job, period_key: str, now: datetime
) -> RunOutcome | None:
    async with session_factory() as db:
        try:
            if not await _claim(db, job.name, period_key, now):
                await db.rollback()
                return None
            await job.run(db, period_key=period_key, now=now)
            await db.commit()
            log.info("job %s done for %s", job.name, period_key)
            return RunOutcome(job=job.name, period_key=period_key, status="done")
        except Exception as exc:
            await db.rollback()
            error = repr(exc)[:ERROR_MAX_CHARS]
            log.exception("job %s failed for %s", job.name, period_key)
    async with session_factory() as db:
        await _record_failure(db, job.name, period_key, now, error)
        await db.commit()
    return RunOutcome(job=job.name, period_key=period_key, status="failed", error=error)


async def run_due(
    session_factory: SessionFactory,
    *,
    now: datetime,
    client: Any = None,
    stop: asyncio.Event,
) -> list[RunOutcome]:
    """Run every due (job, period) once. One fresh session per unit; `stop` is checked between
    units. A job whose due rule raises is logged and skipped; the error is re-raised after the
    other jobs had their turn, so the tick reports `last_tick_ok: false`."""
    now = now.astimezone(UTC)
    outcomes: list[RunOutcome] = []
    first_error: Exception | None = None
    for job in JOBS.values():
        if stop.is_set():
            break
        if job.kind != "db":
            continue  # network jobs (claim running → fetch → finish) arrive with 04-12
        try:
            async with session_factory() as db:
                keys = await job.periods(db, now)
                await db.commit()  # ensure_current may have closed a week
        except Exception as exc:
            log.exception("job %s: due check failed", job.name)
            first_error = first_error or exc
            continue
        for key in keys:
            if stop.is_set():
                break
            outcome = await _run_db_job(session_factory, job, key, now)
            if outcome is not None:
                outcomes.append(outcome)
    if first_error is not None:
        raise first_error
    return outcomes
