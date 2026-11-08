"""SQLite transaction wiring (D-27): BEGIN IMMEDIATE, PRAGMAs, FTS triggers roll back.

The concurrency test uses a real file DB and two engines (two connection pools, like two
processes would): with BEGIN IMMEDIATE, 5 concurrent read-then-write increments must serialize
and end at 5 with no "database is locked". With the old deferred BEGIN the same test ends at 1
(lost updates) or raises "database is locked" on the read-to-write lock upgrade.
"""

from __future__ import annotations

import asyncio
import sqlite3

import pytest
from sqlalchemy import text

from src.core.db import SessionLocal, engine, make_engine
from src.models import Ticket, User


async def test_concurrent_read_then_write_increments_serialize(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path / 'txn.db'}"
    engines = [make_engine(url), make_engine(url)]
    try:
        async with engines[0].begin() as conn:
            await conn.execute(text("CREATE TABLE counter (id INTEGER PRIMARY KEY, n INTEGER)"))
            await conn.execute(text("INSERT INTO counter (id, n) VALUES (1, 0)"))

        async def increment(eng):
            async with eng.begin() as conn:
                n = (await conn.execute(text("SELECT n FROM counter WHERE id = 1"))).scalar_one()
                await asyncio.sleep(0.2)  # widen the race window between the read and the write
                await conn.execute(text("UPDATE counter SET n = :n WHERE id = 1"), {"n": n + 1})

        results = await asyncio.gather(
            *(increment(engines[i % 2]) for i in range(5)), return_exceptions=True
        )
        errors = [r for r in results if isinstance(r, BaseException)]
        assert errors == [], f"writers failed: {errors!r}"

        async with engines[1].connect() as conn:
            final = (await conn.execute(text("SELECT n FROM counter WHERE id = 1"))).scalar_one()
        assert final == 5
    finally:
        for eng in engines:
            await eng.dispose()


def test_sqlite_supports_returning():
    """The scheduler's claim and the inbox use `INSERT … RETURNING` (SQLite 3.35+, RESEARCH A9)."""
    assert sqlite3.sqlite_version_info >= (3, 35), sqlite3.sqlite_version


async def test_pragmas_applied_on_connect(tmp_path):
    eng = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'pragmas.db'}")
    try:
        async with eng.connect() as conn:
            journal = (await conn.execute(text("PRAGMA journal_mode"))).scalar_one()
            busy = (await conn.execute(text("PRAGMA busy_timeout"))).scalar_one()
            sync = (await conn.execute(text("PRAGMA synchronous"))).scalar_one()
            fks = (await conn.execute(text("PRAGMA foreign_keys"))).scalar_one()
        assert journal == "wal"
        assert busy == 5000
        assert sync == 1  # 1 = NORMAL
        assert fks == 1
    finally:
        await eng.dispose()


async def test_begin_is_immediate(tmp_path):
    """A transaction holds the write lock from BEGIN, before it has written anything."""
    path = tmp_path / "lock.db"
    eng = make_engine(f"sqlite+aiosqlite:///{path}")
    try:
        async with eng.begin() as conn:
            await conn.execute(text("CREATE TABLE t (x INTEGER)"))

        async with eng.connect() as conn:
            await conn.execute(text("SELECT 1"))  # read only, yet BEGIN IMMEDIATE took the lock
            other = sqlite3.connect(path, timeout=0, isolation_level=None)
            try:
                with pytest.raises(sqlite3.OperationalError, match="locked"):
                    other.execute("INSERT INTO t VALUES (1)")
            finally:
                other.close()
            await conn.rollback()
    finally:
        await eng.dispose()


async def test_fts_rows_roll_back_with_the_ticket(alice: User):
    async with SessionLocal() as db:
        db.add(
            Ticket(
                title="Rolled back ticket",
                body_md="",
                area="BACKEND",
                status="TODO",
                reporter_id=alice.id,
            )
        )
        await db.flush()
        inside = (
            await db.execute(
                text("SELECT count(*) FROM tickets_fts WHERE tickets_fts MATCH 'Rolled'")
            )
        ).scalar_one()
        assert inside == 1  # the trigger fired inside the transaction
        await db.rollback()

    async with engine.connect() as conn:
        after = (
            await conn.execute(
                text("SELECT count(*) FROM tickets_fts WHERE tickets_fts MATCH 'Rolled'")
            )
        ).scalar_one()
        tickets = (await conn.execute(text("SELECT count(*) FROM tickets"))).scalar_one()
    assert tickets == 0
    assert after == 0
