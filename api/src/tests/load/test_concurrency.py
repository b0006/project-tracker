"""PLAT-05 (D-28): no "database is locked" while the UI, MCP clients, GitHub and the worker all
write at once, plus two negative controls that prove this test can fail.

The main test runs for about 20 s on a migrated file DB with the production engine (WAL,
busy_timeout 5000, BEGIN IMMEDIATE):
- 5 MCP-style writers, each on its own engine, loop create ticket → status change → comment →
  take → report save, every step its own commit through the services, and record how long each
  write took;
- a 50-delivery burst of signed sandbox fixtures (rewritten to this run's tickets) through the real
  receiver, 10 at a time;
- the real worker as a separate OS process (`python -m src.worker`, 0.2 s tick) draining the inbox;
- one in-process `friday_drafts` run at a frozen Friday 15:05 `TEAM_TZ` of the current week;
- 3 readers hitting team status, my work and the ticket list through the app.

Pacing: each writer pauses `WRITER_PAUSE_S` after every write (an MCP tool call is a network round
trip, never a tight loop) and each reader `READER_PAUSE_S` after every request. That is still about
100x the real team's write rate. Unpaced (about 290 commits a second on a laptop) no transaction
held the lock longer than 0.25 s, yet a waiter could lose the lock for the whole busy_timeout:
SQLite's busy handler retries on a back-off and is not fair, so a long waiter keeps losing to
fresh callers. That ceiling is far outside this deployment (9 people), so the test checks a
realistic overload, not SQLite's raw starvation point.

It then requires: no task raised (`OperationalError` or anything else), the worker log has no
"database is locked", every delivery was applied (`done`; the ones the receiver stores as
`ignored` stay so by design), no write took 5 s or more, the sandbox tickets end where the
sandbox scenario says and every writer's ticket is IN_PROGRESS and taken by its writer.

Control A: two engines with plain deferred BEGIN (no BEGIN IMMEDIATE listener), both read, then
both write: SQLite refuses the read-to-write upgrade with "database is locked".
Control B: a production session writes and then sleeps 6 s before commit (a GitHub call inside
a transaction); a second writer gives up after busy_timeout with "database is locked".

Run with `pytest -m load -q src/tests/load` (the default run deselects it).
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.core.security import hash_password
from src.main import app
from src.models import Cycle, GithubDelivery, ScheduledRun, Ticket, User
from src.services import comment_service, cycle_service, report_service, ticket_service
from src.worker import scheduler

from ..github_helpers import URL, load_fixture, signed, webhook_secret  # noqa: F401
from ..test_github_scenarios import EXPECTED_STATUSES, SANDBOX
from .conftest import LoadDb, WorkerProcess

pytestmark = pytest.mark.load

RUN_SECONDS = 20.0
WRITERS = 5
READERS = 3
BURST = 50
BATCH = 10
WRITER_PAUSE_S = 0.1
READER_PAUSE_S = 0.2
WRITE_CEILING_S = 5.0  # busy_timeout: a write that waited this long was about to fail
PASSWORD = "pw-load-12345678"
# Two more handled deliveries that change no status (a tag push never links; another owner's repo
# is stored ignored) bring the 48-delivery sandbox sequence to 50.
EXTRA = ["push_tag", "push_other_owner"]

Write = Callable[[AsyncSession], Awaitable[object]]


# ── Seed ─────────────────────────────────────────────────────────────────────


async def _seed_users(factory: async_sessionmaker[AsyncSession]) -> list[int]:
    pw = hash_password(PASSWORD)
    async with factory() as db:
        users = [
            User(
                username=f"writer{i}",
                name=f"Writer {i}",
                password_hash=pw,
                is_active=True,
                role="lead" if i == 0 else "member",
            )
            for i in range(WRITERS)
        ]
        db.add_all(users)
        await db.commit()
        return [u.id for u in users]


async def _create(db: AsyncSession, actor_id: int, title: str) -> Ticket:
    actor = await db.get(User, actor_id)
    return await ticket_service.create_ticket(
        db,
        actor=actor,
        title=title,
        body_md="",
        area="BACKEND",
        status="TODO",
        priority="MEDIUM",
        type="TASK",
        assignees=[],
        labels=[],
        due_date=None,
    )


async def _sandbox_tickets(factory: async_sessionmaker[AsyncSession], reporter: int) -> dict:
    keys: dict[int, int] = {}
    for key in EXPECTED_STATUSES:
        async with factory() as db:
            keys[key] = (await _create(db, reporter, f"sandbox key {key}")).id
            await db.commit()
    return keys


def _frozen_friday() -> datetime:
    """Friday 15:05 `TEAM_TZ` of the current ISO week, as UTC (the friday_drafts due time + 5 min)."""
    tz = cycle_service._tz()
    today = datetime.now(tz).date()
    friday = today - timedelta(days=today.weekday()) + timedelta(days=4)
    return datetime(friday.year, friday.month, friday.day, 15, 5, tzinfo=tz).astimezone(UTC)


# ── Load tasks ───────────────────────────────────────────────────────────────


class Recorder:
    def __init__(self) -> None:
        self.latencies: list[float] = []

    async def write(self, factory: async_sessionmaker[AsyncSession], fn: Write):
        started = time.monotonic()
        async with factory() as db:
            result = await fn(db)
            await db.commit()
        self.latencies.append(time.monotonic() - started)
        await asyncio.sleep(WRITER_PAUSE_S)
        return result


async def _writer(
    rec: Recorder, factory: async_sessionmaker[AsyncSession], user_id: int, deadline: float
) -> list[int]:
    """create → IN_PROGRESS → comment → take → report save, each its own commit, until deadline."""
    made: list[int] = []
    n = 0
    while time.monotonic() < deadline:
        n += 1
        ticket = await rec.write(
            factory, lambda db, n=n: _create(db, user_id, f"load {user_id}/{n}")
        )
        tid = ticket.id
        made.append(tid)

        async def _start(db: AsyncSession, tid: int = tid):
            actor = await db.get(User, user_id)
            t = await ticket_service.get_ticket_by_ref(db, tid)
            return await ticket_service.update_ticket(
                db, actor=actor, ticket=t, patch={"status": "IN_PROGRESS"}
            )

        async def _comment(db: AsyncSession, tid: int = tid):
            author = await db.get(User, user_id)
            t = await ticket_service.get_ticket_by_ref(db, tid)
            return await comment_service.add_comment(db, ticket=t, author=author, body_md="on it")

        async def _take(db: AsyncSession, tid: int = tid):
            actor = await db.get(User, user_id)
            return await cycle_service.take_ticket(db, actor=actor, ref=tid)

        async def _report(db: AsyncSession, n: int = n):
            actor = await db.get(User, user_id)
            view = await report_service.open_report(db, actor=actor, cycle_ref="current")
            return await report_service.save_report(
                db,
                actor=actor,
                report_id=view.id,
                done=f"done {n}",
                planned="more",
                problems="",
                revision=view.report.revision,
            )

        for step in (_start, _comment, _take, _report):
            await rec.write(factory, step)
    return made


async def _reader(client: AsyncClient, username: str, deadline: float) -> int:
    r = await client.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
    assert r.status_code == 200, r.text
    auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
    reads = 0
    while time.monotonic() < deadline:
        for path in ("/api/v1/team/status", "/api/v1/me/work", "/api/v1/tickets?view=active"):
            r = await client.get(path, headers=auth)
            assert r.status_code == 200, (path, r.status_code, r.text)
            reads += 1
            await asyncio.sleep(READER_PAUSE_S)
    return reads


async def _burst(client: AsyncClient, keys: dict[int, int]) -> list[str]:
    """The 50 deliveries in batches of 10 posted at once, a batch every ~2.5 s."""
    names = SANDBOX + EXTRA[: BURST - len(SANDBOX)]
    assert len(names) == BURST
    bodies = [signed(load_fixture(n, keys=keys), guid=str(uuid.uuid4())) for n in names]

    async def post(raw: bytes, headers: dict[str, str]) -> str:
        r = await client.post(URL, content=raw, headers=headers)
        assert r.status_code == 202, r.text
        return r.json()["status"]

    answers: list[str] = []
    for start in range(0, BURST, BATCH):
        batch = bodies[start : start + BATCH]
        answers += await asyncio.gather(*(post(raw, h) for raw, h in batch))
        await asyncio.sleep(2.5)
    return answers


async def _friday(factory: async_sessionmaker[AsyncSession]) -> list[scheduler.RunOutcome]:
    await asyncio.sleep(3)  # in the middle of the load
    return await scheduler.run_due(factory, now=_frozen_friday(), stop=asyncio.Event())


async def _count(factory: async_sessionmaker[AsyncSession], status: str) -> int:
    async with factory() as db:
        n = (
            await db.execute(
                select(func.count())
                .select_from(GithubDelivery)
                .where(GithubDelivery.status == status)
            )
        ).scalar_one()
        await db.rollback()
        return n


async def _wait_drained(factory: async_sessionmaker[AsyncSession], timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if await _count(factory, "pending") == 0:
            return
        await asyncio.sleep(0.2)
    raise AssertionError("the worker did not drain the inbox in time")


# ── The load test ────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("webhook_secret")
async def test_concurrent_ui_mcp_webhook_and_worker_writes_never_lock(
    load_db: LoadDb, worker_process: WorkerProcess
):
    user_ids = await _seed_users(load_db.factory)
    keys = await _sandbox_tickets(load_db.factory, user_ids[0])
    engines: list[AsyncEngine] = []
    factories = []
    for _ in range(WRITERS):
        eng, fac = load_db.new_factory()
        engines.append(eng)
        factories.append(fac)
    rec = Recorder()

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            deadline = time.monotonic() + RUN_SECONDS
            tasks = {
                **{
                    f"writer{i}": _writer(rec, factories[i], user_ids[i], deadline)
                    for i in range(WRITERS)
                },
                **{f"reader{i}": _reader(client, f"writer{i}", deadline) for i in range(READERS)},
                "burst": _burst(client, keys),
                "friday": _friday(load_db.factory),
            }
            results = dict(
                zip(
                    tasks,
                    await asyncio.gather(*tasks.values(), return_exceptions=True),
                    strict=True,
                )
            )
        failures = {k: v for k, v in results.items() if isinstance(v, BaseException)}
        locked = {k: v for k, v in failures.items() if isinstance(v, OperationalError)}
        assert locked == {}, f"OperationalError under load: {locked!r}"
        assert failures == {}, f"load tasks failed: {failures!r}"

        await _wait_drained(load_db.factory, timeout=60)
        code = worker_process.stop()
        log = worker_process.log()
        assert code == 0, log
        assert "database is locked" not in log, log
        assert "OperationalError" not in log and "Traceback" not in log, log
    finally:
        for eng in engines:
            await eng.dispose()

    # Every write finished well inside busy_timeout, and there were plenty of them.
    assert len(rec.latencies) >= WRITERS * 5, len(rec.latencies)
    assert max(rec.latencies) < WRITE_CEILING_S, max(rec.latencies)
    assert all(results[f"reader{i}"] > 0 for i in range(READERS))

    # All 50 stored; every queued one applied, none failed, none left pending.
    answers = results["burst"]
    queued = answers.count("queued")
    assert "duplicate" not in answers
    assert await _count(load_db.factory, "pending") == 0
    assert await _count(load_db.factory, "failed") == 0
    assert await _count(load_db.factory, "done") == queued
    assert await _count(load_db.factory, "ignored") == BURST - queued

    # The Friday job ran once for this week (here or in the worker, whichever claimed it).
    outcomes = results["friday"]
    assert all(o.status == "done" for o in outcomes), outcomes
    async with load_db.factory() as db:
        active = (await db.execute(select(Cycle).where(Cycle.status == "active"))).scalar_one()
        runs = (
            (
                await db.execute(
                    select(ScheduledRun).where(
                        ScheduledRun.job == "friday_drafts",
                        ScheduledRun.period_key == active.key,
                    )
                )
            )
            .scalars()
            .all()
        )
        assert [r.status for r in runs] == ["done"]

        # The sandbox tickets end where the sandbox scenario says (order-independent recompute).
        statuses = {k: (await db.get(Ticket, tid)).status for k, tid in keys.items()}
        assert statuses == EXPECTED_STATUSES

        # Every writer's ticket is in progress and taken by its writer.
        for i in range(WRITERS):
            for tid in results[f"writer{i}"]:
                t = await ticket_service.get_ticket_by_ref(db, tid)
                assert t.status == "IN_PROGRESS", (tid, t.status)
                assert [u.id for u in t.assignees] == [user_ids[i]], tid
        await db.rollback()


# ── Negative controls: the same checks do catch a lock ───────────────────────


def _deferred_engine(url: str) -> AsyncEngine:
    """The production PRAGMAs, but a plain deferred BEGIN instead of BEGIN IMMEDIATE."""
    eng = create_async_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(eng.sync_engine, "connect")
    def _pragmas(dbapi_connection, _record):
        dbapi_connection.isolation_level = None
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.close()

    @event.listens_for(eng.sync_engine, "begin")
    def _begin_deferred(conn):
        conn.exec_driver_sql("BEGIN")

    return eng


async def test_control_a_deferred_transactions_lock_on_the_read_to_write_upgrade(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path / 'deferred.db'}"
    first, second = _deferred_engine(url), _deferred_engine(url)
    try:
        async with first.begin() as conn:
            await conn.execute(text("CREATE TABLE counter (id INTEGER PRIMARY KEY, n INTEGER)"))
            await conn.execute(text("INSERT INTO counter (id, n) VALUES (1, 0)"))

        both_read = [asyncio.Event(), asyncio.Event()]

        async def increment(eng: AsyncEngine, me: int) -> None:
            async with eng.begin() as conn:
                n = (await conn.execute(text("SELECT n FROM counter WHERE id = 1"))).scalar_one()
                both_read[me].set()
                await both_read[1 - me].wait()  # both hold a read snapshot, then both write
                await conn.execute(text("UPDATE counter SET n = :n WHERE id = 1"), {"n": n + 1})

        started = time.monotonic()
        results = await asyncio.gather(
            increment(first, 0), increment(second, 1), return_exceptions=True
        )
        errors = [r for r in results if isinstance(r, BaseException)]
        assert errors, "deferred transactions should have hit a lock"
        with pytest.raises(OperationalError, match="database is locked"):
            raise errors[0]
        # SQLite refuses the upgrade at once (deadlock avoidance), it never waits busy_timeout.
        assert time.monotonic() - started < WRITE_CEILING_S
    finally:
        await first.dispose()
        await second.dispose()


async def test_control_b_a_slow_call_inside_a_transaction_locks_out_other_writers(
    load_db: LoadDb,
):
    (reporter,) = await _seed_users_one(load_db.factory)
    other_engine, other = load_db.new_factory()
    holding = asyncio.Event()

    async def slow_writer() -> None:
        async with load_db.factory() as db:
            await _create(db, reporter, "held across a fake GitHub call")
            holding.set()
            await asyncio.sleep(6)  # a network call inside the transaction: the bug
            await db.commit()

    async def second_writer() -> None:
        await holding.wait()
        async with other() as db:
            await _create(db, reporter, "the victim")
            await db.commit()

    try:
        started = time.monotonic()
        results = await asyncio.gather(slow_writer(), second_writer(), return_exceptions=True)
        assert results[0] is None, results[0]
        with pytest.raises(OperationalError, match="database is locked"):
            if isinstance(results[1], BaseException):
                raise results[1]
        assert time.monotonic() - started >= WRITE_CEILING_S  # it waited out busy_timeout first
    finally:
        await other_engine.dispose()


async def _seed_users_one(factory: async_sessionmaker[AsyncSession]) -> list[int]:
    async with factory() as db:
        u = User(
            username="slow",
            name="Slow",
            password_hash=hash_password(PASSWORD),
            is_active=True,
            role="member",
        )
        db.add(u)
        await db.commit()
        return [u.id]
