"""calendar: per-user time zones and the meeting calendar (Phase 7)

D-01, D-36 (CONTEXT of Phase 7).

- users.timezone: the user's IANA zone (VARCHAR(64), NULL). NULL means "the team default"
  (`settings.TEAM_TZ`), so existing rows need no backfill and a `TEAM_TZ` change moves every
  default user with it. Written only through `core/timezones.stored` (a name in the accepted
  set, never the team zone itself) and read only through `core/timezones.effective`. `users`
  is not an FTS table: a plain in-place ADD COLUMN, no rebuild.
- meetings (D-10, D-13): one row per series, AUTOINCREMENT so an id (and the ICS UID built on
  it) is never reused. The first occurrence is stored as the organizer's wall time
  (`start_local`, `YYYY-MM-DDTHH:MM`) in `tz`, never as a UTC instant; occurrences are expanded
  on read by `core/recurrence`. CHECKs: title 1..120 characters, `kind`, `recurrence`
  (once | weekly | biweekly), `audience` (team | selected), `duration_min` 5..480. A cancel is
  soft (`cancelled_at` / `cancelled_by`); meetings are never deleted.
- meeting_attendees: the people of a `selected` meeting (a `team` meeting has none: its audience
  is every active non-system user at read time). Both FKs cascade.
- meeting_exceptions (D-14): one skip or move per (meeting, original local date); a move has a
  `start_local`, a skip has none (ck_meeting_exceptions_move_start).
- meeting_rsvps (D-18) and meeting_occurrence_notes (D-19): keyed by the original local date,
  so they survive a move. A notes page path is linked to one occurrence only (UNIQUE).
- users.meeting_remind_24h, users.meeting_remind_15m, users.meeting_15m_quiet_bypass (D-23):
  the per-user reminder switches, BOOLEAN NOT NULL DEFAULT true, so existing rows get every
  reminder (and the 15-minute one through quiet hours). Plain ADD COLUMN with a server default.
- meeting_changes (D-11, A6): the append-only history of every meeting write and the notices'
  source. AUTOINCREMENT; UPDATE and DELETE are refused by the two triggers below (the 0019
  form, mirrored in `tests/conftest.py`). Its FK to meetings has no ON DELETE.

Later plans of Phase 7 extend this file (it is never deployed between them): each adds its own
`_<part>_up` / `_<part>_down` helper pair, `upgrade()` runs the parts in order and
`downgrade()` runs them in reverse. It never rebuilds `tickets` or `comments` (no batch mode on
them), so their FTS triggers survive.

Timestamps are DateTime(timezone=True); the models wrap them in UTCDateTime. No app import.

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-09

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# --- users.timezone (D-01) -------------------------------------------------------------------


def _users_timezone_up() -> None:
    op.add_column("users", sa.Column("timezone", sa.String(length=64), nullable=True))


def _users_timezone_down() -> None:
    # SQLite >= 3.35 drops a plain column in place (no rebuild).
    op.drop_column("users", "timezone")


# --- the meeting tables (D-10, D-11, D-13, D-14, D-18, D-19, A6) ------------------------------

_MEETING_CHANGES_TRIGGERS = ("meeting_changes_no_update", "meeting_changes_no_delete")


def _meetings_up() -> None:
    op.create_table(
        "meetings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("tz", sa.String(length=64), nullable=False),
        sa.Column("start_local", sa.String(length=16), nullable=False),
        sa.Column("duration_min", sa.Integer(), nullable=False),
        sa.Column("recurrence", sa.String(length=10), nullable=False),
        sa.Column("until_date", sa.Date(), nullable=True),
        sa.Column("audience", sa.String(length=10), nullable=False),
        sa.Column("call_url", sa.String(length=500), nullable=True),
        sa.Column("agenda_md", sa.Text(), nullable=False, server_default=""),
        sa.Column("doc_path", sa.String(length=200), nullable=True),
        sa.Column("organizer_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.CheckConstraint("length(title) BETWEEN 1 AND 120", name="ck_meetings_title_len"),
        sa.CheckConstraint(
            "kind IN ('intro', 'sync', 'retro', 'demo', 'rehearsal', 'one_on_one', 'other')",
            name="ck_meetings_kind",
        ),
        sa.CheckConstraint("duration_min BETWEEN 5 AND 480", name="ck_meetings_duration"),
        sa.CheckConstraint(
            "recurrence IN ('once', 'weekly', 'biweekly')", name="ck_meetings_recurrence"
        ),
        sa.CheckConstraint("audience IN ('team', 'selected')", name="ck_meetings_audience"),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "meeting_attendees",
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
    )
    op.create_index("ix_meeting_attendees_user_id", "meeting_attendees", ["user_id"])
    op.create_table(
        "meeting_exceptions",
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("occurrence_date", sa.Date(), primary_key=True),
        sa.Column("action", sa.String(length=4), nullable=False),
        sa.Column("start_local", sa.String(length=16), nullable=True),
        sa.Column("duration_min", sa.Integer(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("action IN ('skip', 'move')", name="ck_meeting_exceptions_action"),
        sa.CheckConstraint(
            "duration_min IS NULL OR duration_min BETWEEN 5 AND 480",
            name="ck_meeting_exceptions_duration",
        ),
        sa.CheckConstraint(
            "(action = 'move') = (start_local IS NOT NULL)",
            name="ck_meeting_exceptions_move_start",
        ),
    )
    op.create_table(
        "meeting_rsvps",
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("occurrence_date", sa.Date(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("response", sa.String(length=5), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "response IN ('going', 'maybe', 'cant')", name="ck_meeting_rsvps_response"
        ),
    )
    op.create_table(
        "meeting_occurrence_notes",
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("occurrence_date", sa.Date(), primary_key=True),
        sa.Column("doc_path", sa.String(length=200), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("doc_path", name="uq_meeting_occurrence_notes_doc_path"),
    )
    op.create_table(
        "meeting_changes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("meeting_id", sa.Integer(), sa.ForeignKey("meetings.id"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("occurrence_date", sa.Date(), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('create', 'edit', 'cancel', 'skip', 'move', 'restore', 'notes', 'rsvp')",
            name="ck_meeting_changes_kind",
        ),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_meeting_changes_meeting_id_id", "meeting_changes", ["meeting_id", "id"])
    op.execute(
        "CREATE TRIGGER meeting_changes_no_update "
        "BEFORE UPDATE ON meeting_changes "
        "BEGIN SELECT RAISE(ABORT, 'meeting_changes is append-only'); END;"
    )
    op.execute(
        "CREATE TRIGGER meeting_changes_no_delete "
        "BEFORE DELETE ON meeting_changes "
        "BEGIN SELECT RAISE(ABORT, 'meeting_changes is append-only'); END;"
    )


def _meetings_down() -> None:
    for trigger in _MEETING_CHANGES_TRIGGERS:
        op.execute(f"DROP TRIGGER IF EXISTS {trigger}")
    op.drop_index("ix_meeting_changes_meeting_id_id", table_name="meeting_changes")
    op.drop_table("meeting_changes")
    op.drop_table("meeting_occurrence_notes")
    op.drop_table("meeting_rsvps")
    op.drop_table("meeting_exceptions")
    op.drop_index("ix_meeting_attendees_user_id", table_name="meeting_attendees")
    op.drop_table("meeting_attendees")
    op.drop_table("meetings")


# --- users meeting reminder switches (D-23) ---------------------------------------------------

_MEETING_PREFS = ("meeting_remind_24h", "meeting_remind_15m", "meeting_15m_quiet_bypass")


def _meeting_prefs_up() -> None:
    # users is not an FTS table: plain in-place ADD COLUMN (the 0017 telegram_notify form).
    for column in _MEETING_PREFS:
        op.add_column(
            "users", sa.Column(column, sa.Boolean(), nullable=False, server_default=sa.true())
        )


def _meeting_prefs_down() -> None:
    for column in reversed(_MEETING_PREFS):
        op.drop_column("users", column)


def upgrade() -> None:
    _users_timezone_up()
    _meetings_up()
    _meeting_prefs_up()


def downgrade() -> None:
    _meeting_prefs_down()
    _meetings_down()
    _users_timezone_down()
