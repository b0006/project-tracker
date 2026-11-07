"""Weekly cycles (D-08) and cycle membership history (D-15).

`cycles` holds one row per ISO week in `TEAM_TZ` that anyone touched; past weeks are never
created after the fact. `cycle_tickets` is the record of membership: planned, added mid-cycle,
carried, done, removed. `tickets.cycle_id` is only the current-pointer cache. Only
`services/cycle_service.py` writes either one (the pointer through `ticket_service.update_ticket`).

Every timestamp is `UTCDateTime` (D-10), so values read back as aware UTC. The constraint and
index names match migration 0009 exactly, so `alembic check` stays clean.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.cycle_calendar import cycle_key
from ..core.types import UTCDateTime
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Cycle(Base):
    __tablename__ = "cycles"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    iso_year: Mapped[int] = mapped_column(Integer, nullable=False)
    iso_week: Mapped[int] = mapped_column(Integer, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="planned")
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    summary_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)

    __table_args__ = (
        CheckConstraint("status IN ('planned', 'active', 'closed')", name="ck_cycles_status"),
        UniqueConstraint("iso_year", "iso_week", name="uq_cycles_iso_week"),
        Index("ix_cycles_starts_at", "starts_at"),
        # Exactly one active cycle (D-08). Closing must be flushed before activating the next.
        Index(
            "uq_cycles_one_active",
            "status",
            unique=True,
            sqlite_where=text("status = 'active'"),
        ),
    )

    @property
    def key(self) -> str:
        return cycle_key(self.iso_year, self.iso_week)


class CycleTicket(Base):
    __tablename__ = "cycle_tickets"

    cycle_id: Mapped[int] = mapped_column(ForeignKey("cycles.id"), primary_key=True)
    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True
    )
    added_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    added_mid_cycle: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    outcome: Mapped[str | None] = mapped_column(String(16), nullable=True)
    carried_to_cycle_id: Mapped[int | None] = mapped_column(ForeignKey("cycles.id"), nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "outcome IS NULL OR outcome IN ('done', 'wontfix', 'carried', 'removed')",
            name="ck_cycle_tickets_outcome",
        ),
        Index("ix_cycle_tickets_ticket_id", "ticket_id"),
    )
