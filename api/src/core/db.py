"""Async SQLite engine + session factory.

SQLite quirks we care about:
- `check_same_thread=False` — required for multi-threaded FastAPI.
- WAL mode via PRAGMA on connect — enables concurrent reads while a writer holds the lock.
- FOREIGN KEYS ON — not default in sqlite; required for cascade behavior to work.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from .config import settings

engine = create_async_engine(
    settings.database_url,
    echo=False,
    future=True,
    # StaticPool only for :memory: tests; default NullPool otherwise is fine.
    poolclass=StaticPool if ":memory:" in settings.database_url else None,
    connect_args={"check_same_thread": False},
)


@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session
