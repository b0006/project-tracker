"""Async SQLite engine + session factory.

Transactions (D-27): every transaction starts with `BEGIN IMMEDIATE`, so it takes the SQLite
write lock up front instead of upgrading a read lock mid-transaction (which fails at once with
"database is locked" and ignores busy_timeout). Writers therefore serialize cleanly and
read-then-write code cannot lose updates. The cost: a session holds the write lock for its whole
transaction, even when it only reads. Keep transactions short, never open a second session
inside one (that deadlocks on itself), and commit or roll back before streaming a response.

SQLite settings applied on every new connection:
- `isolation_level = None` on the driver connection, so pysqlite never emits its own BEGIN;
  the `begin` listener below emits `BEGIN IMMEDIATE` instead (the SQLAlchemy-documented recipe).
- `foreign_keys=ON`: not the SQLite default; cascades depend on it.
- `journal_mode=WAL`: readers do not block the writer.
- `busy_timeout=5000`: wait up to 5 s for the write lock before failing.
- `synchronous=NORMAL`: safe with WAL, far fewer fsyncs.
- `check_same_thread=False`: aiosqlite runs the connection on its own worker thread.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from .config import settings


def make_engine(url: str) -> AsyncEngine:
    """Build an async SQLite engine with the PRAGMAs and BEGIN IMMEDIATE wiring above."""
    eng = create_async_engine(
        url,
        echo=False,
        # StaticPool only for :memory: tests; the default pool otherwise is fine.
        poolclass=StaticPool if ":memory:" in url else None,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(eng.sync_engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record):
        # dbapi_connection is SQLAlchemy's aiosqlite adapter; its isolation_level setter runs on
        # aiosqlite's worker thread. None = the driver never starts a transaction by itself.
        dbapi_connection.isolation_level = None
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

    @event.listens_for(eng.sync_engine, "begin")
    def _begin_immediate(conn):
        # Take the write lock up front; waits up to busy_timeout for another writer to finish.
        conn.exec_driver_sql("BEGIN IMMEDIATE")

    return eng


engine = make_engine(settings.database_url)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session
