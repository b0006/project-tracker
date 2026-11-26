"""Scheduled jobs (D-04, D-05): the registry, when each job is due, and the `scheduled_runs` claim.

A DB job claims its period and does its work in ONE transaction: `INSERT … ON CONFLICT(job,
period_key) DO NOTHING RETURNING id` writes the row as `done` with `attempts = 1`, the job runs in
the same session, and the commit publishes both. A second run in the same period, a restart or a
second worker finds the row and skips. Because claim and work commit together, a crash never
leaves a stuck `running` row.

A failing run is rolled back (its drafts and reminders vanish with the claim) and recorded in a
new transaction as `failed` with `attempts + 1` and a sanitised, truncated error
(`errors.describe_error`, the inbox's rule: no SQL parameters, no payload text). A `failed` row is
re-claimed no sooner than `RETRY_AFTER` after it *finished* (`finished_at` is the real end of the
run, `_finished_at`, never the tick's start) and only while `attempts < MAX_ATTEMPTS`, so a
broken job runs at most three times per period. A `db_schema_refresh` run that hit GitHub's rate
limit (`db_schema_service.NO_RETRY_CODES`) is not retried at all: its period's attempts are used
up, and the next push, Resync or nightly period tries again.

A network job (D-22, D-23) must never hold the database while it waits on GitHub, so it claims
differently: the claim writes the row as `running` and commits; the job then runs with no session
open (its runner opens short ones); a fresh session marks the row `done` or `failed`. A crash
mid-run leaves `running`, which a later run reclaims once `started_at` is `STALE_RUNNING` old.
Reclaims and retries count as attempts, so a job that keeps crashing the worker stops after
three. While a network job runs, `keepalive` (the loop's heartbeat writer) is called every
`KEEPALIVE_SECONDS`, so a 10-minute nightly reconcile does not make the worker look dead.

Jobs: `friday_drafts` (period = cycle key), `daily_reminder` (period = today's `TEAM_TZ` date on
a weekday once `DAILY_DUE_TIME` has passed, never another day; not run at all while
`DAILY_REMINDER_ENABLED` is off, through its `enabled`), `meeting_notify` (period = the UTC
minute like `2026-11-12T16:45Z`, the current minute only; skipped while `MEETING_NOTIFY_ENABLED`
is off; its dedupe is the `meeting_notices` ledger, not the claim), `prune` (period = `TEAM_TZ` date),
`github_reconcile` (period = `TEAM_TZ` date, due from 03:00, only with a token) and
`github_delivery_sweep` (period = UTC half-hour like `2026-11-08T03:30Z`, only with a token,
`GITHUB_HOOK_ID` and `GITHUB_HOOK_SCOPE`) and `docs_sync` (period = the docs bundle key,
`docs_service.bundle_key`: a hash of the bundled repo docs plus `OUTLINE_VERSION`, so it runs once
per release that changes the docs; a code-only outline change bumps `OUTLINE_VERSION`. A broken
bundle fails the run before any write and archives nothing). The run also rebuilds the team
pages' sections from their current versions, so an outline change reaches them too) and
`db_schema_refresh` (Phase 11, a network job: period `n:<TEAM_TZ date>` from 03:00, so also on the
first tick after a deploy, plus `r:<request_seq>` while a refresh request is pending; runs
whenever `DB_SCHEMA_REPO` is set, with or without a token) and `pr_digest` (Phase 12, a DB job:
period = the `TEAM_TZ` hour like `h:2026-11-11T12`, the current hour only; the leads' PR digests
through `pr_digest_service`).

Catch-up: `friday_drafts` is due for the active cycle from its Friday 15:00 `TEAM_TZ` and for
the previous week's cycle (an existing row, never created), so a worker that was down on Friday
runs the job once on Monday. Older weeks are never caught up. `daily_reminder` catches up only
within the same team day: a run on a later day never reminds for an earlier one (stale period).

Only UTC instants are bound in WHERE clauses; `now` always comes from the caller.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Any, Literal

from sqlalchemy import and_, or_, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..core.config import docs_source_dir, settings
from ..core.cycle_calendar import first_last_day, parse_cycle_key, prev_week
from ..models import Cycle, ScheduledRun
from ..services import cycle_service, db_schema_service, docs_service, pr_digest_service
from . import jobs
from .errors import Interrupted, describe_error

log = logging.getLogger("tracker.worker")

MAX_ATTEMPTS = 3
RETRY_AFTER = timedelta(seconds=60)
# Friday 15:00 in TEAM_TZ (12:00 UTC for Moscow); zoneinfo does the conversion anyway.
FRIDAY_DUE_LOCAL = time(15, 0)
# The nightly reconcile: from 03:00 TEAM_TZ, once per local date.
NIGHTLY_DUE_LOCAL = time(3, 0)
# A `running` network claim older than this belongs to a crashed worker (the nightly reconcile's
# budget is 10 minutes).
STALE_RUNNING = timedelta(minutes=30)
KEEPALIVE_SECONDS = 15.0

SessionFactory = async_sessionmaker[AsyncSession]


def _finished_at(now: datetime) -> datetime:
    """The instant a run ended: the wall clock, never before the tick's `now` (WR-07). `now` is
    the tick's start and also `started_at`; a 10-minute reconcile that failed must not look
    finished 10 minutes ago, or `RETRY_AFTER` would already have passed."""
    return max(now, datetime.now(UTC))


def _always(_client: Any) -> bool:
    return True


@dataclass(frozen=True)
class Job:
    """A registered job. `periods(db, now)` returns the period keys that are due at `now`.
    A DB job's `run(db, *, period_key, now)` does the work and only flushes; a network job's
    `run(session_factory, *, client, period_key, now, stop)` opens its own short sessions and
    raises `Interrupted` soon after `stop` (the worker's shutdown event) is set (WR-06).
    `enabled(client)` says whether the job may run at all (a token, the hook settings, the
    job's own on/off setting); `needs` names that prerequisite for the lead's jobs view
    (`GET /system/jobs`). A `quiet` job (the minute `meeting_notify`, A18) logs its done line at
    DEBUG; its failures still log at ERROR."""

    name: str
    kind: Literal["db", "network"]
    run: Callable[..., Awaitable[None]]
    periods: Callable[[AsyncSession, datetime], Awaitable[list[str]]]
    enabled: Callable[[Any], bool] = _always
    needs: (
        Literal[
            "token",
            "token_and_hook",
            "daily_reminder_enabled",
            "meeting_notify_enabled",
            "db_schema_enabled",
            "pr_digest_enabled",
        ]
        | None
    ) = None
    quiet: bool = False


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


async def _daily_reminder_keys(_db: AsyncSession, now: datetime) -> list[str]:
    """Today's `TEAM_TZ` date on weekdays once `DAILY_DUE_TIME` has passed (D-16); never another
    day, so a worker that was down overnight never reminds for yesterday (stale period). The
    off switch is the job's `enabled` (`_daily_reminder_on`), which `run_due` checks first."""
    local = now.astimezone(cycle_service._tz())
    if local.weekday() >= 5 or local.time() < settings.daily_due_time:
        return []
    return [local.date().isoformat()]


async def _run_daily_reminder(db: AsyncSession, *, period_key: str, now: datetime) -> None:
    today = now.astimezone(cycle_service._tz()).date()
    if period_key != today.isoformat():  # a stale period does nothing
        return
    await jobs.daily_reminder(db, day=today, now=now)


async def _today_key(_db: AsyncSession, now: datetime) -> list[str]:
    """One period per `TEAM_TZ` day (`2026-11-13`), due at any time of that day."""
    return [now.astimezone(cycle_service._tz()).date().isoformat()]


async def _run_prune(db: AsyncSession, *, period_key: str, now: datetime) -> None:
    await jobs.prune(db, now=now)


async def _nightly_key(_db: AsyncSession, now: datetime) -> list[str]:
    """The `TEAM_TZ` date, once 03:00 local has passed (00:00 UTC for Moscow)."""
    local = now.astimezone(cycle_service._tz())
    return [local.date().isoformat()] if local.time() >= NIGHTLY_DUE_LOCAL else []


def half_hour_key(now: datetime) -> str:
    """The UTC half-hour bucket of `now`: `2026-11-08T03:30Z`."""
    at = now.astimezone(UTC)
    return f"{at:%Y-%m-%dT%H}:{'30' if at.minute >= 30 else '00'}Z"


async def _half_hour_keys(_db: AsyncSession, now: datetime) -> list[str]:
    return [half_hour_key(now)]


def minute_key(now: datetime) -> str:
    """The UTC minute of `now`: `2026-11-12T16:45Z` (the `meeting_notify` period, D-20)."""
    return f"{now.astimezone(UTC):%Y-%m-%dT%H:%M}Z"


async def _minute_keys(_db: AsyncSession, now: datetime) -> list[str]:
    return [minute_key(now)]


async def _run_meeting_notify(db: AsyncSession, *, period_key: str, now: datetime) -> None:
    # Only the current minute: a stale period (a failed row retried a minute later) does nothing,
    # since the current minute's own run catches up on its own (the ledger dedupes).
    if period_key != minute_key(now):
        return
    await jobs.meeting_notify(db, now=now)


async def _hour_keys(_db: AsyncSession, now: datetime) -> list[str]:
    return [pr_digest_service.hour_key(now)]


async def _run_pr_digest(db: AsyncSession, *, period_key: str, now: datetime) -> None:
    # Only the current hour: a stale period (a failed row retried after the hour turned) does
    # nothing; the current hour's own run picks the work up.
    if period_key != pr_digest_service.hour_key(now):
        return
    await jobs.pr_digest(db, now=now)


def _pr_digest_on(_client: Any) -> bool:
    """The one runtime check of `PR_DIGEST_ENABLED` (`run_due` skips the job when it is off)."""
    return settings.PR_DIGEST_ENABLED


def _has_client(client: Any) -> bool:
    return client is not None


def _has_hook(client: Any) -> bool:
    return client is not None and bool(settings.GITHUB_HOOK_ID and settings.GITHUB_HOOK_SCOPE)


def _daily_reminder_on(_client: Any) -> bool:
    """The one runtime check of `DAILY_REMINDER_ENABLED` (`run_due` skips the job when it is
    off). `github_service._off_reason` reads the same setting only to label the jobs view."""
    return settings.DAILY_REMINDER_ENABLED


def _meeting_notify_on(_client: Any) -> bool:
    """The one runtime check of `MEETING_NOTIFY_ENABLED` (`run_due` skips the job when off)."""
    return settings.MEETING_NOTIFY_ENABLED


async def _run_reconcile(
    session_factory: SessionFactory,
    *,
    client: Any,
    period_key: str,
    now: datetime,
    stop: asyncio.Event | None = None,
) -> None:
    await jobs.github_reconcile(session_factory, client=client, now=now, stop=stop)


async def _run_sweep(
    session_factory: SessionFactory,
    *,
    client: Any,
    period_key: str,
    now: datetime,
    stop: asyncio.Event | None = None,
) -> None:
    await jobs.github_delivery_sweep(session_factory, client=client, now=now, stop=stop)


async def _docs_bundle_key(_db: AsyncSession, now: datetime) -> list[str]:
    """One period per bundle content (`docs_service.bundle_key`), due at once."""
    return [docs_service.bundle_key(docs_source_dir())]


async def _run_docs_sync(db: AsyncSession, *, period_key: str, now: datetime) -> None:
    # Flushes only: the claim and the synced pages commit together (or roll back together).
    await docs_service.sync_repo_docs(db, root=docs_source_dir(), source_ref=period_key)
    # WR-03: the key also changes with OUTLINE_VERSION, and then the team pages' sections (their
    # anchors and search text) must be re-derived too, not only the repo pages'. A few team pages
    # per run, once per bundle key, so it is always done.
    await docs_service.rebuild_team_sections(db)


def _db_schema_on(_client: Any) -> bool:
    """`DB_SCHEMA_REPO` is set. No token needed: the job reads anonymously without one."""
    return db_schema_service.enabled()


async def _db_schema_keys(db: AsyncSession, now: datetime) -> list[str]:
    """`n:<TEAM_TZ date>` once 03:00 local has passed (the nightly rule), plus `r:<request_seq>`
    while a refresh request is pending (a push or the lead's Resync)."""
    keys = [f"n:{key}" for key in await _nightly_key(db, now)]
    st = await db_schema_service.state(db)
    if db_schema_service.pending(st):
        keys.append(f"r:{st.request_seq}")
    return keys


async def _run_db_schema(
    session_factory: SessionFactory,
    *,
    client: Any,
    period_key: str,
    now: datetime,
    stop: asyncio.Event | None = None,
) -> None:
    if period_key.startswith("r:"):
        # A request an earlier run already handled (the nightly period of the same tick, or a
        # run between two ticks) needs no GitHub call: the page is as fresh as it gets.
        async with session_factory() as db:
            handled = (await db_schema_service.state(db)).handled_seq
            await db.commit()
        if handled >= int(period_key.removeprefix("r:")):
            return
    await jobs.db_schema_refresh(session_factory, client=client, now=now, stop=stop)


JOBS: dict[str, Job] = {
    "friday_drafts": Job(
        name="friday_drafts", kind="db", run=_run_friday, periods=_friday_period_keys
    ),
    "daily_reminder": Job(
        name="daily_reminder",
        kind="db",
        run=_run_daily_reminder,
        periods=_daily_reminder_keys,
        enabled=_daily_reminder_on,
        needs="daily_reminder_enabled",
    ),
    "meeting_notify": Job(
        name="meeting_notify",
        kind="db",
        run=_run_meeting_notify,
        periods=_minute_keys,
        enabled=_meeting_notify_on,
        needs="meeting_notify_enabled",
        quiet=True,
    ),
    "prune": Job(name="prune", kind="db", run=_run_prune, periods=_today_key),
    "github_reconcile": Job(
        name="github_reconcile",
        kind="network",
        run=_run_reconcile,
        periods=_nightly_key,
        enabled=_has_client,
        needs="token",
    ),
    "github_delivery_sweep": Job(
        name="github_delivery_sweep",
        kind="network",
        run=_run_sweep,
        periods=_half_hour_keys,
        enabled=_has_hook,
        needs="token_and_hook",
    ),
    "docs_sync": Job(name="docs_sync", kind="db", run=_run_docs_sync, periods=_docs_bundle_key),
    "db_schema_refresh": Job(
        name="db_schema_refresh",
        kind="network",
        run=_run_db_schema,
        periods=_db_schema_keys,
        enabled=_db_schema_on,
        needs="db_schema_enabled",
    ),
    # Phase 12, hourly, listed last.
    "pr_digest": Job(
        name="pr_digest",
        kind="db",
        run=_run_pr_digest,
        periods=_hour_keys,
        enabled=_pr_digest_on,
        needs="pr_digest_enabled",
        quiet=True,
    ),
}


def _log_done(job: Job, period_key: str) -> None:
    log.log(
        logging.DEBUG if job.quiet else logging.INFO, "job %s done for %s", job.name, period_key
    )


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
    db: AsyncSession,
    job: str,
    period_key: str,
    *,
    started_at: datetime,
    finished_at: datetime,
    error: str,
) -> None:
    """Upsert the row as `failed` with one more attempt (a `done` row is never overwritten).
    `started_at` is the claim instant, `finished_at` the instant the run ended."""
    stmt = sqlite_insert(ScheduledRun).values(
        job=job,
        period_key=period_key,
        status="failed",
        attempts=1,
        started_at=started_at,
        finished_at=finished_at,
        error=error,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["job", "period_key"],
        set_={
            "status": "failed",
            "attempts": ScheduledRun.attempts + 1,
            "error": stmt.excluded.error,
            "started_at": stmt.excluded.started_at,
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
            _log_done(job, period_key)
            return RunOutcome(job=job.name, period_key=period_key, status="done")
        except Exception as exc:
            await db.rollback()
            error = describe_error(exc)
            log.exception("job %s failed for %s", job.name, period_key)
    async with session_factory() as db:
        await _record_failure(
            db,
            job.name,
            period_key,
            started_at=now,
            finished_at=_finished_at(now),
            error=error,
        )
        await db.commit()
    return RunOutcome(job=job.name, period_key=period_key, status="failed", error=error)


# ── Network jobs: claim `running` and commit, work with no session, finish ──────────────


async def _claim_network(db: AsyncSession, job: str, period_key: str, now: datetime) -> bool:
    """Claim (job, period) as `running`: a fresh row, a `running` row left by a crash
    (`started_at` at least `STALE_RUNNING` ago) or a `failed` row due for a retry; reclaims and
    retries only while `attempts < MAX_ATTEMPTS`. The caller commits before the work starts."""
    fresh = (
        sqlite_insert(ScheduledRun)
        .values(
            job=job,
            period_key=period_key,
            status="running",
            attempts=1,
            started_at=now,
            finished_at=None,
        )
        .on_conflict_do_nothing(index_elements=["job", "period_key"])
        .returning(ScheduledRun.id)
    )
    if (await db.execute(fresh)).scalar_one_or_none() is not None:
        return True
    again = (
        update(ScheduledRun)
        .where(
            ScheduledRun.job == job,
            ScheduledRun.period_key == period_key,
            ScheduledRun.attempts < MAX_ATTEMPTS,
            or_(
                and_(
                    ScheduledRun.status == "running",
                    ScheduledRun.started_at <= now - STALE_RUNNING,
                ),
                and_(
                    ScheduledRun.status == "failed",
                    ScheduledRun.finished_at <= now - RETRY_AFTER,
                ),
            ),
        )
        .values(
            status="running",
            attempts=ScheduledRun.attempts + 1,
            error=None,
            started_at=now,
            finished_at=None,
        )
        .returning(ScheduledRun.id)
        .execution_options(synchronize_session=False)
    )
    return (await db.execute(again)).scalar_one_or_none() is not None


async def _finish_network(
    session_factory: SessionFactory,
    job: str,
    period_key: str,
    now: datetime,
    *,
    error: str | None,
    final: bool = False,
) -> None:
    """Mark the claimed row `done` or `failed`. A `final` failure also uses up the period's
    attempts, so it is never retried (a rate limit: a retry would only spend more quota)."""
    values: dict[str, Any] = {
        "status": "failed" if error else "done",
        "finished_at": now,
        "error": error,
    }
    if final:
        values["attempts"] = MAX_ATTEMPTS
    async with session_factory() as db:
        await db.execute(
            update(ScheduledRun)
            .where(
                ScheduledRun.job == job,
                ScheduledRun.period_key == period_key,
                ScheduledRun.status == "running",
            )
            .values(**values)
            .execution_options(synchronize_session=False)
        )
        await db.commit()


async def _keeping_alive(work: Awaitable[None], keepalive: Callable[[], None] | None) -> None:
    task = asyncio.ensure_future(work)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=KEEPALIVE_SECONDS)
            if done:
                break
            if keepalive is not None:
                try:
                    keepalive()
                except OSError:
                    log.exception("could not write the heartbeat")
    finally:
        if not task.done():
            task.cancel()
    task.result()


async def _run_network_job(
    session_factory: SessionFactory,
    job: Job,
    period_key: str,
    now: datetime,
    *,
    client: Any,
    keepalive: Callable[[], None] | None,
    stop: asyncio.Event,
) -> RunOutcome | None:
    async with session_factory() as db:
        if not await _claim_network(db, job.name, period_key, now):
            await db.rollback()
            return None
        await db.commit()  # the claim is visible before GitHub is called
    try:
        await _keeping_alive(
            job.run(session_factory, client=client, period_key=period_key, now=now, stop=stop),
            keepalive,
        )
    except Exception as exc:
        # GitHub errors carry a code and a status only, never a token, header or body.
        error = describe_error(exc)
        final = False
        if isinstance(exc, Interrupted):
            # SIGTERM: `failed`, so the next worker retries after RETRY_AFTER (one attempt used).
            log.info("job %s interrupted for %s: the worker is stopping", job.name, period_key)
        elif isinstance(exc, db_schema_service.DbSchemaRefreshError):
            # A coded failure the runner already logged: no traceback (it would only repeat it).
            log.info("job %s failed for %s (%s)", job.name, period_key, exc.code)
            # Review IN-03: a retry 60 s later falls in the same rate-limit hour and only spends
            # more of the anonymous quota. The next push, Resync or nightly period tries again.
            final = exc.code in db_schema_service.NO_RETRY_CODES
        else:
            log.exception("job %s failed for %s", job.name, period_key)
        await _finish_network(
            session_factory, job.name, period_key, _finished_at(now), error=error, final=final
        )
        return RunOutcome(job=job.name, period_key=period_key, status="failed", error=error)
    await _finish_network(session_factory, job.name, period_key, _finished_at(now), error=None)
    _log_done(job, period_key)
    return RunOutcome(job=job.name, period_key=period_key, status="done")


async def run_due(
    session_factory: SessionFactory,
    *,
    now: datetime,
    client: Any = None,
    stop: asyncio.Event,
    keepalive: Callable[[], None] | None = None,
) -> list[RunOutcome]:
    """Run every due (job, period) once. One fresh session per unit; `stop` is checked between
    units and handed to the network jobs, which stop mid-run on it (WR-06). `client` is the
    loop's GitHub client (None without a token: the token-only network jobs are not due, while
    `db_schema_refresh` opens an anonymous client of its own). A job whose due rule raises is logged and skipped; the error is re-raised after the
    other jobs had their turn, so the tick reports `last_tick_ok: false`."""
    now = now.astimezone(UTC)
    outcomes: list[RunOutcome] = []
    first_error: Exception | None = None
    for job in JOBS.values():
        if stop.is_set():
            break
        if not job.enabled(client):
            continue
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
            if job.kind == "network":
                outcome = await _run_network_job(
                    session_factory, job, key, now, client=client, keepalive=keepalive, stop=stop
                )
            else:
                outcome = await _run_db_job(session_factory, job, key, now)
            if outcome is not None:
                outcomes.append(outcome)
    if first_error is not None:
        raise first_error
    return outcomes
