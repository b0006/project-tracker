from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Notification(Base):
    __tablename__ = "notifications"
    # A NULL event is a server notice with no ticket behind it, only the Friday report reminder
    # (D-06 as amended, migration 0012). `notification_service.notify_user` refuses any other
    # reason, so app code can never trip this.
    __table_args__ = (
        CheckConstraint(
            "event_id IS NOT NULL OR reason = 'report_reminder'",
            name="ck_notifications_event_or_reminder",
        ),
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
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False, index=True
    )
