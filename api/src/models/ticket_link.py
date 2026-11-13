"""Ticket dependencies (Phase 9, D-05): `ticket_id` needs `depends_on_id`.

A ticket needs another when it cannot be finished before that one is closed. "Blocks" is the
inverse, computed on read, never stored. Deleting either ticket drops the link (FK cascade). The
table is written only by `ticket_service` (`create_ticket`, `update_ticket` and the single-link
helpers), so every change passes the one rule and writes its `DEPENDENCY_CHANGE` event
(`test_layering.py` locks it).

The constraint and index names and the FK `ondelete` options match `…_ticket_links.py` exactly,
so `alembic check` stays clean. No relationships: async lazy loads go stale after a ticket
update, so services read links in batched queries instead (as `models/tz.py` explains).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class TicketLink(Base):
    """`ticket_id` needs `depends_on_id`. Deleting either ticket drops the link."""

    __tablename__ = "ticket_links"

    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True
    )
    depends_on_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        CheckConstraint("ticket_id <> depends_on_id", name="ck_ticket_links_not_self"),
        Index("ix_ticket_links_depends_on_id", "depends_on_id"),
    )
