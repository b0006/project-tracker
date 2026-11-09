"""The product ТЗ (Phase 5.3, D-01, D-03, D-04): its items, the ticket links and the importer's
link records.

`tz_items` holds one row per ТЗ item; `code` (`TZ-CHAT-03`) is parsed only by
`core/tz_codes.normalise_code`, and `status` is set only by a lead through `tz_service`. The
suggestion from linked tickets is computed on read, never stored. `ticket_tz_links` says which
tickets implement which items; `tz_link_imports` records every link the ТЗ importer ever made, so
a re-import never puts back a link someone removed. `tz_service` owns these tables; links are
written by `ticket_service` too (the ticket field).

Every timestamp is `UTCDateTime`. The constraint and index names and the FK `ondelete` options
match the ТЗ migration (`…_tz_coverage.py`) exactly, so `alembic check` stays clean. No
relationships: async lazy loads go stale after a ticket update, so the service reads items and
links in batched queries instead (as `models/roadmap.py` explains).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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


class TzItem(Base):
    __tablename__ = "tz_items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    section: Mapped[str] = mapped_column(String(32), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    optional: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    spec_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="NOT_STARTED", server_default="NOT_STARTED"
    )
    status_set_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    status_set_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)

    __table_args__ = (
        CheckConstraint(
            "status IN ('NOT_STARTED', 'IN_PROGRESS', 'DONE', 'DROPPED')",
            name="ck_tz_items_status",
        ),
        UniqueConstraint("code", name="uq_tz_items_code"),
        # Ids are never reused, so a link record never names a later item.
        {"sqlite_autoincrement": True},
    )


class TicketTzLink(Base):
    """A ticket implements a ТЗ item. Deleting either drops the link."""

    __tablename__ = "ticket_tz_links"

    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True
    )
    tz_item_id: Mapped[int] = mapped_column(
        ForeignKey("tz_items.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (Index("ix_ticket_tz_links_tz_item_id", "tz_item_id"),)


class TzLinkImport(Base):
    """A link the ТЗ importer made for one imported ticket (D-04), kept after the link is removed
    so a re-import never adds it back."""

    __tablename__ = "tz_link_imports"

    ticket_import_id: Mapped[int] = mapped_column(
        ForeignKey("ticket_imports.id", ondelete="CASCADE"), primary_key=True
    )
    tz_item_id: Mapped[int] = mapped_column(
        ForeignKey("tz_items.id", ondelete="CASCADE"), primary_key=True
    )
    imported_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
