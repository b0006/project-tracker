"""Scheduled job runs (D-04): one row per (job, period), the worker's claim and its record.

`UNIQUE(job, period_key)` (uq_scheduled_runs_job_period) is the claim: a job runs for a period only
if its INSERT … ON CONFLICT DO NOTHING wins, so two workers or a restart never run the same Friday
job twice. `status` is `running | done | failed`; `attempts` counts retries of a failed run.

Every timestamp is `UTCDateTime`. The constraint names match migration 0012 exactly, so
`alembic check` stays clean.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class ScheduledRun(Base):
    __tablename__ = "scheduled_runs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job: Mapped[str] = mapped_column(String(64), nullable=False)
    # The period the run covers: a cycle key (`2026-W46`), a date or a UTC half-hour bucket.
    period_key: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    __table_args__ = (
        CheckConstraint("status IN ('running', 'done', 'failed')", name="ck_scheduled_runs_status"),
        UniqueConstraint("job", "period_key", name="uq_scheduled_runs_job_period"),
    )
