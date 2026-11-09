from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Notification(Base):
    __tablename__ = "notifications"
    # A NULL event is a server notice with no ticket behind it. Three event-less reasons exist:
    # the Friday report reminder (D-06 as amended, migration 0012), `member_joined`, the leads'
    # bell notice that someone registered themselves (D-21, migration 0015), and
    # `daily_reminder`, the 13:00 nudge to post today's daily (Phase 5.4 D-16, the flow migration
    # `*_daily.py`). `notification_service.notify_user` refuses any other reason, so app code can
    # never trip this. Name and text must match the flow migration's `_CHECK_DAILY` exactly.
    # AUTOINCREMENT (Phase 6, A2, migration 0017): ids are never reused, even after the top row is
    # deleted, so the Telegram fan-out watermark over notifications.id is exact (the flow
    # migration's rebuild keeps it).
    __table_args__ = (
        CheckConstraint(
            "event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined', "
            "'daily_reminder')",
            name="ck_notifications_event_or_reminder",
        ),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id: Mapped[int | None] = mapped_column(
        ForeignKey("activity_events.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # Why this user got it (D-21): mention > review_requested > assigned > watching (migration 0011).
    reason: Mapped[str] = mapped_column(
        String(20), nullable=False, default="watching", server_default="watching"
    )
    # Where the bell entry leads when there is no event (`/report` for the reminder).
    link: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # The account an event-less notice is about (`member_joined`: who registered). Kept NULL when
    # that account row is ever deleted (migration 0015).
    subject_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_notifications_subject_user_id_users", ondelete="SET NULL"),
        nullable=True,
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False, index=True
    )
