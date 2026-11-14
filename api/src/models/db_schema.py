"""The database schema page's refresh state (Phase 11, D-14, D-16, migration 0023).

`DbSchemaState`: the single row (`id = 1`, ck_db_schema_state_one_row) the worker's
`db_schema_refresh` job and the lead's status read. A push that may touch the schema file and the
lead's Resync bump `request_seq`; the job handles every request up to the `request_seq` it read
and stores it in `handled_seq`, so several requests between two ticks coalesce into one fetch.
The rest records the last check: when it ran (`checked_at`), the last success (`ok_at`), its
outcome (`updated`, `unchanged` or `error`), an error **code** (never a message, a URL or a
response body), the repo, branch and path of the last good check (`source_key`), the commit and
blob shas with the commit time, and the generator version that wrote the page (a generator change
regenerates it). Counts and codes only. 11-04 owns the logic; under the `create_all` test schema
the row is created on first use, like `telegram_state`.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base


class DbSchemaState(Base):
    __tablename__ = "db_schema_state"

    # Always 1 (ck_db_schema_state_one_row).
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    request_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    handled_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    ok_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    commit_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # A short error code, never text.
    error: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # "<repo>|<branch>|<path>" of the last good check (`db_schema_service.source_key`), or "file"
    # after the dev CLI's `db-schema-refresh --file`: a config change refetches.
    source_key: Mapped[str | None] = mapped_column(String(400), nullable=True)
    commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    blob_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    generator_version: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        CheckConstraint("id = 1", name="ck_db_schema_state_one_row"),
        CheckConstraint(
            "outcome IS NULL OR outcome IN ('updated', 'unchanged', 'error')",
            name="ck_db_schema_state_outcome",
        ),
    )
