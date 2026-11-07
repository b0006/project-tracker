"""Friday reports (D-06, D-07): the member's mutable draft and its append-only snapshots.

`weekly_reports` is one row per (user, cycle), edited with the optimistic `revision` counter.
`weekly_report_submissions` is insert-only: migration 0011 (and `tests/conftest.py`) install
BEFORE UPDATE / BEFORE DELETE triggers that abort any change, so a submitted report can never be
rewritten or removed, whatever the code does. Only `services/report_service.py` writes either.

Every timestamp is `UTCDateTime` (D-10 of Phase 2). The constraint and index names match
migration 0011 exactly, so `alembic check` stays clean. No relationships and no `ondelete`:
users and cycles are never deleted.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class WeeklyReport(Base):
    __tablename__ = "weekly_reports"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("cycles.id"), nullable=False)
    done_text: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    planned_text: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    problems_text: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    __table_args__ = (UniqueConstraint("user_id", "cycle_id", name="uq_weekly_reports_user_cycle"),)


class WeeklyReportSubmission(Base):
    __tablename__ = "weekly_report_submissions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("weekly_reports.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("cycles.id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    done_text: Mapped[str] = mapped_column(Text, nullable=False)
    planned_text: Mapped[str] = mapped_column(Text, nullable=False)
    problems_text: Mapped[str] = mapped_column(Text, nullable=False)
    rendered_text: Mapped[str] = mapped_column(Text, nullable=False)
    # [{"key": "UL-12", "title": "…"}] for every key the sections reference, titles at submit time.
    ticket_refs_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    submitted_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    submitted_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    __table_args__ = (
        UniqueConstraint("report_id", "version", name="uq_weekly_report_submissions_version"),
        Index("ix_weekly_report_submissions_cycle_user", "cycle_id", "user_id"),
    )
