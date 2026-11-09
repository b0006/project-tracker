"""The async daily (Phase 5.4, D-08..D-11): one post per person per `TEAM_TZ` day and the ticket
links derived from its text.

`daily_posts` holds the three sections (Progress / Blocker / Help, Markdown) of one person's day,
edited that day only with the optimistic `revision` counter. `created_at` is the first save (the
post's `posted_at`), `updated_at` the last; `on_time` is derived on read, never stored.
`daily_post_tickets` is derived: `services/daily_service.py` rewrites it from the text on every
save, one row per (ticket, section) the sections name, so blocker mentions are queryable without
re-parsing. Only `daily_service` writes either table.

Every timestamp is `UTCDateTime`. The constraint, index and table-arg names match the flow
migration (`…_daily.py`) exactly, so `alembic check` stays clean. No relationships: the service
reads the users and tickets it needs in batched queries.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class DailyPost(Base):
    """One person's daily for one `TEAM_TZ` day (D-08). Users are never deleted: a plain FK."""

    __tablename__ = "daily_posts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    progress_md: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    blocker_md: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    help_md: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("user_id", "day", name="uq_daily_posts_user_day"),
        Index("ix_daily_posts_day", "day"),
        # Ids are never reused (the 0016 `phases` precedent).
        {"sqlite_autoincrement": True},
    )


class DailyPostTicket(Base):
    """A ticket a post's section names (D-08). Both FKs cascade: deleting a ticket removes its
    rows and keeps the post."""

    __tablename__ = "daily_post_tickets"

    post_id: Mapped[int] = mapped_column(
        ForeignKey("daily_posts.id", ondelete="CASCADE"), primary_key=True
    )
    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True
    )
    section: Mapped[str] = mapped_column(String(10), primary_key=True)

    __table_args__ = (
        CheckConstraint(
            "section IN ('progress', 'blocker', 'help')", name="ck_daily_post_tickets_section"
        ),
        Index("ix_daily_post_tickets_ticket_section", "ticket_id", "section"),
    )
