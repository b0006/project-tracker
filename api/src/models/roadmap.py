"""The roadmap (Phase 5.2, D-01, D-04, D-07): phases, their dependency edges and the importer's
provenance rows.

`phases` holds lead-edited roadmap phases; `num` is a string ("5", "5.2", "999.4"), parsed and
ordered only by `core/phase_nums.py`, and a first segment of 999 marks the backlog (derived,
never stored). `phase_links` holds "phase_id depends on depends_on_id"; "blocks" is the inverse,
computed on read. `ticket_imports` records each ticket the roadmap importer created, so a
re-import never duplicates one, and `phase_imports` each phase it created or matched, so a
re-import finds a phase the lead renumbered and never recreates one the lead deleted. `tickets.phase_id` (in `ticket.py`) points a ticket at its phase.
Only `services/roadmap_service.py` writes these tables.

Every timestamp is `UTCDateTime`. The constraint and index names match the roadmap migration
(`…_roadmap.py`) exactly, so `alembic check` stays clean. No relationships: async lazy loads go
stale after a ticket update, so the service reads phases and links in batched queries instead.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Phase(Base):
    __tablename__ = "phases"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    num: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    area: Mapped[str] = mapped_column(String(20), nullable=False)
    goal: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    success_criteria: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="TODO", server_default="TODO"
    )
    spec_labels: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    schedule: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # The planned window (0025, ADR 0031): inclusive calendar days, both set or both NULL
    # (`core/phase_track.check_window`, enforced by `roadmap_service`, the one writer).
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    optional: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    notes_md: Mapped[str | None] = mapped_column(Text, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        CheckConstraint("status IN ('TODO', 'IN_PROGRESS', 'DONE')", name="ck_phases_status"),
        UniqueConstraint("num", name="uq_phases_num"),
        # Ids are never reused (0016), so an import record never names a later phase.
        {"sqlite_autoincrement": True},
    )


class PhaseLink(Base):
    """`phase_id` depends on `depends_on_id`. Deleting either phase drops the edge."""

    __tablename__ = "phase_links"

    phase_id: Mapped[int] = mapped_column(
        ForeignKey("phases.id", ondelete="CASCADE"), primary_key=True
    )
    depends_on_id: Mapped[int] = mapped_column(
        ForeignKey("phases.id", ondelete="CASCADE"), primary_key=True
    )

    __table_args__ = (
        CheckConstraint("phase_id <> depends_on_id", name="ck_phase_links_not_self"),
        Index("ix_phase_links_depends_on_id", "depends_on_id"),
    )


class PhaseImport(Base):
    """One phase the roadmap importer created or matched, keyed by (source, the file's phase
    number). `phase_id` is NULL once the lead deleted the phase, so a re-import skips it."""

    __tablename__ = "phase_imports"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    phase_id: Mapped[int | None] = mapped_column(
        ForeignKey("phases.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    source_key: Mapped[str] = mapped_column(String(32), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    imported_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        UniqueConstraint("source", "source_key", name="uq_phase_imports_source_key"),
        Index("ix_phase_imports_phase_id", "phase_id"),
        {"sqlite_autoincrement": True},
    )


class TicketImport(Base):
    """One ticket the roadmap importer created, keyed by (source, source_key) (D-17)."""

    __tablename__ = "ticket_imports"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ticket_id: Mapped[int | None] = mapped_column(
        ForeignKey("tickets.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    source_key: Mapped[str] = mapped_column(String(600), nullable=False)
    tz_refs: Mapped[list] = mapped_column(JSON, nullable=False, default=list, server_default="[]")
    extra: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default="{}")
    imported_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    imported_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        UniqueConstraint("source", "source_key", name="uq_ticket_imports_source_key"),
        Index("ix_ticket_imports_ticket_id", "ticket_id"),
    )
