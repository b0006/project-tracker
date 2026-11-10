"""The meeting calendar (Phase 7, D-10, D-11, D-13, D-14, D-18, D-19, A6).

`meetings` holds one series: the first occurrence as the organizer's wall time (`start_local`,
`YYYY-MM-DDTHH:MM`) in `tz`, never a UTC instant, so a weekly 20:00 Berlin stays 20:00 Berlin
across DST. Occurrences are expanded on read by `core/recurrence`, keyed by their original local
date (`occurrence_date`), which `meeting_exceptions`, `meeting_rsvps` and
`meeting_occurrence_notes` use as their key, so a move keeps its answers and notes.
`meeting_attendees` lists the people of a `selected` meeting; a `team` meeting has no rows (its
audience is every active non-system user at read time). `meeting_changes` is the append-only
history of every write (DB triggers, mirrored in `tests/conftest.py`) and the notices' source.

Only `services/meeting_service.py` writes these tables. Every timestamp is `UTCDateTime`. The
constraint, index and table-arg names match the calendar migration (`…_calendar.py`) exactly, so
`alembic check` stays clean. No relationships: the service reads what it needs in batched
queries.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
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


class Meeting(Base):
    """One meeting series (D-10). Never deleted: a cancel is soft (`cancelled_at`)."""

    __tablename__ = "meetings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    # The organizer's IANA zone (checked by `core.timezones.normalise_zone`).
    tz: Mapped[str] = mapped_column(String(64), nullable=False)
    # The first occurrence's wall time in `tz`, `YYYY-MM-DDTHH:MM` (`core.recurrence`).
    start_local: Mapped[str] = mapped_column(String(16), nullable=False)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False)
    recurrence: Mapped[str] = mapped_column(String(10), nullable=False)
    until_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    audience: Mapped[str] = mapped_column(String(10), nullable=False)
    call_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    agenda_md: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    doc_path: Mapped[str | None] = mapped_column(String(200), nullable=True)
    organizer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    cancelled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        CheckConstraint("length(title) BETWEEN 1 AND 120", name="ck_meetings_title_len"),
        CheckConstraint(
            "kind IN ('intro', 'sync', 'retro', 'demo', 'rehearsal', 'one_on_one', 'other')",
            name="ck_meetings_kind",
        ),
        CheckConstraint("duration_min BETWEEN 5 AND 480", name="ck_meetings_duration"),
        CheckConstraint(
            "recurrence IN ('once', 'weekly', 'biweekly')", name="ck_meetings_recurrence"
        ),
        CheckConstraint("audience IN ('team', 'selected')", name="ck_meetings_audience"),
        # Ids are never reused: the ICS UID is built on them (the 0016 `phases` precedent).
        {"sqlite_autoincrement": True},
    )


class MeetingAttendee(Base):
    """A person of a `selected` meeting (D-09, D-10)."""

    __tablename__ = "meeting_attendees"

    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )

    __table_args__ = (Index("ix_meeting_attendees_user_id", "user_id"),)


class MeetingException(Base):
    """A skip or a move of one occurrence, keyed by its original local date (D-14)."""

    __tablename__ = "meeting_exceptions"

    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True
    )
    occurrence_date: Mapped[date] = mapped_column(Date, primary_key=True)
    action: Mapped[str] = mapped_column(String(4), nullable=False)
    # A move's new wall time in the meeting's `tz` (`YYYY-MM-DDTHH:MM`). NULL for a skip, except
    # a skip of a moved occurrence, which keeps the move's time and duration (R3 WR-01).
    start_local: Mapped[str | None] = mapped_column(String(16), nullable=True)
    duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)

    __table_args__ = (
        CheckConstraint("action IN ('skip', 'move')", name="ck_meeting_exceptions_action"),
        CheckConstraint(
            "duration_min IS NULL OR duration_min BETWEEN 5 AND 480",
            name="ck_meeting_exceptions_duration",
        ),
        CheckConstraint(
            "action = 'skip' OR start_local IS NOT NULL",
            name="ck_meeting_exceptions_move_start",
        ),
    )


class MeetingRsvp(Base):
    """One attendee's answer for one occurrence (D-18): the latest value only."""

    __tablename__ = "meeting_rsvps"

    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True
    )
    occurrence_date: Mapped[date] = mapped_column(Date, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    response: Mapped[str] = mapped_column(String(5), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)

    __table_args__ = (
        CheckConstraint("response IN ('going', 'maybe', 'cant')", name="ck_meeting_rsvps_response"),
    )


class MeetingOccurrenceNote(Base):
    """The Docs page holding one occurrence's notes (D-19)."""

    __tablename__ = "meeting_occurrence_notes"

    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True
    )
    occurrence_date: Mapped[date] = mapped_column(Date, primary_key=True)
    doc_path: Mapped[str] = mapped_column(String(200), nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)

    __table_args__ = (UniqueConstraint("doc_path", name="uq_meeting_occurrence_notes_doc_path"),)


class MeetingChange(Base):
    """One meeting write (D-11, A6), append-only: UPDATE and DELETE abort (DB triggers).
    Not a ticket event: never `activity_events`, never `log_event` (D-34)."""

    __tablename__ = "meeting_changes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # No ON DELETE: meetings are never deleted.
    meeting_id: Mapped[int] = mapped_column(ForeignKey("meetings.id"), nullable=False)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    occurrence_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)

    __table_args__ = (
        CheckConstraint(
            "kind IN ('create', 'edit', 'cancel', 'skip', 'move', 'restore', 'notes', 'rsvp')",
            name="ck_meeting_changes_kind",
        ),
        Index("ix_meeting_changes_meeting_id_id", "meeting_id", "id"),
        {"sqlite_autoincrement": True},
    )


class MeetingNotifyCursor(Base):
    """How far the `meeting_notify` job has read one meeting's `meeting_changes` (D-20, A5): the
    id of the last row of the last fully processed burst. Only `meeting_notify_service` writes
    it; `meeting_changes` itself is never updated."""

    __tablename__ = "meeting_notify_cursors"

    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True
    )
    last_change_id: Mapped[int] = mapped_column(Integer, nullable=False)


class MeetingNotice(Base):
    """The meeting notices' dedupe ledger (D-20, A4): a bell notice is written only when its
    row is new (`INSERT … ON CONFLICT DO NOTHING RETURNING`, in the job's transaction). `kind` is
    the notice reason, `variant` tells notices of the same kind and occurrence apart
    (`c<change id>` for a change notice). Pruned after 30 days."""

    __tablename__ = "meeting_notices"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    occurrence_date: Mapped[date] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    variant: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "meeting_id",
            "occurrence_date",
            "kind",
            "variant",
            name="uq_meeting_notices_key",
        ),
        Index("ix_meeting_notices_created_at", "created_at"),
        {"sqlite_autoincrement": True},
    )


class CalendarFeed(Base):
    """One user's calendar subscription (D-26, CAL-06). The `ulcal_` token is a read credential
    shown once: only its sha256 is stored. A regenerate replaces the row; a revoke deletes it.
    Only `calendar_feed_service` writes it."""

    __tablename__ = "calendar_feeds"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    token_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    # Touched at most once an hour (`calendar_feed_service.TOUCH_INTERVAL`), never per fetch.
    last_fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    __table_args__ = (UniqueConstraint("token_sha256", name="uq_calendar_feeds_token_sha256"),)
