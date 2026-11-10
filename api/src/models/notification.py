from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Notification(Base):
    __tablename__ = "notifications"
    # A NULL event is a server notice with no ticket behind it. Eight event-less reasons exist:
    # the Friday report reminder (D-06 as amended, migration 0012), `member_joined`, the leads'
    # bell notice that someone registered themselves (D-21, migration 0015), `daily_reminder`,
    # the 13:00 nudge to post today's daily (Phase 5.4 D-16), and the five meeting notices
    # `meeting_created`, `meeting_changed`, `meeting_cancelled`, `meeting_reminder` and
    # `meeting_rsvp` (Phase 7 D-21, the calendar migration `*_calendar.py`).
    # `notification_service.notify_user` refuses any other reason, so app code can never trip
    # this. Name and text must match the calendar migration's `_CHECK_CALENDAR` exactly.
    # AUTOINCREMENT (Phase 6, A2, migration 0017): ids are never reused, even after the top row is
    # deleted, so the Telegram fan-out watermark over notifications.id is exact (every later
    # rebuild keeps it).
    __table_args__ = (
        CheckConstraint(
            "event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined', "
            "'daily_reminder', 'meeting_created', 'meeting_changed', 'meeting_cancelled', "
            "'meeting_reminder', 'meeting_rsvp')",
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
    # The meeting a meeting notice is about (the five `meeting_*` reasons). Kept NULL when that
    # meeting row is ever deleted (meetings are soft-cancelled, so normally it stays).
    meeting_id: Mapped[int | None] = mapped_column(
        ForeignKey("meetings.id", name="fk_notifications_meeting_id_meetings", ondelete="SET NULL"),
        nullable=True,
    )
    # What a meeting notice needs to be worded in the reader's zone (occurrence date, UTC start,
    # old start for a move, reminder lead, RSVP answer), written by the worker's `meeting_notify`
    # job; NULL for every other reason.
    payload_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False, index=True
    )
