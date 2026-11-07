"""Alembic migration environment.

Uses the sync sqlite URL even though the app uses aiosqlite — Alembic wants sync. Alembic builds
its own pysqlite engine here, so the app engine's hooks in `src/core/db.py` do not apply.

Online migrations are transactional (D-27, D-40): each revision runs in its own
`BEGIN IMMEDIATE` transaction, so a failing migration leaves the DB at the previous revision.
FTS5 virtual tables and their shadow tables are not in the ORM metadata and are excluded from
autogenerate, which keeps `alembic check` meaningful.

`render_as_batch=True` keeps autogenerate SQLite-friendly, except on `tickets` and `comments`:
`process_revision_directives` (`src/core/migration_guard.py`) renders their column and index
changes as plain ops and refuses anything that would need a batch rebuild, because a rebuild drops
the FTS5 triggers (D-29, WR-10).
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, event, pool

from src.core.config import settings
from src.core.migration_guard import process_revision_directives
from src.models import Base  # importing src.models registers every model on Base.metadata

config = context.config

# Override the sqlalchemy.url with the sync variant of our app DB URL
sync_url = settings.database_url.replace("sqlite+aiosqlite://", "sqlite://")
config.set_main_option("sqlalchemy.url", sync_url)

if config.config_file_name:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,  # sqlite friendly; never for tickets/comments, see the guard
        process_revision_directives=process_revision_directives,
    )
    with context.begin_transaction():
        context.run_migrations()


def _include_object(obj, name, type_, reflected, compare_to):
    # tickets_fts, comments_fts and their shadow tables (tickets_fts_data, ...) live outside
    # the ORM metadata; without this, autogenerate wants to drop them.
    return not (type_ == "table" and name and (name.endswith("_fts") or "_fts_" in name))


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    @event.listens_for(connectable, "connect")
    def _no_driver_begin(dbapi_connection, _connection_record):
        # The driver must not start transactions itself; the begin listener does it.
        # No foreign_keys=ON here: batch table rebuilds need foreign keys off.
        dbapi_connection.isolation_level = None
        dbapi_connection.execute("PRAGMA busy_timeout=5000")

    @event.listens_for(connectable, "begin")
    def _begin_immediate(conn):
        conn.exec_driver_sql("BEGIN IMMEDIATE")

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,  # never for tickets/comments, see the guard
            process_revision_directives=process_revision_directives,
            transactional_ddl=True,
            transaction_per_migration=True,
            include_object=_include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
