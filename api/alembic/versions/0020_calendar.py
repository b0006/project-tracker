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
  `start_local`, a skip has none unless it skipped a moved occurrence, when it keeps the move's
  time (R3 WR-01; ck_meeting_exceptions_move_start).
- meeting_rsvps (D-18) and meeting_occurrence_notes (D-19): keyed by the original local date,
  so they survive a move. A notes page path is linked to one occurrence only (UNIQUE).
- users.meeting_remind_24h, users.meeting_remind_15m, users.meeting_15m_quiet_bypass (D-23):
  the per-user reminder switches, BOOLEAN NOT NULL DEFAULT true, so existing rows get every
  reminder (and the 15-minute one through quiet hours). Plain ADD COLUMN with a server default.
- meeting_changes (D-11, A6): the append-only history of every meeting write and the notices'
  source. AUTOINCREMENT; UPDATE and DELETE are refused by the two triggers below (the 0019
  form, mirrored in `tests/conftest.py`). Its FK to meetings has no ON DELETE.
- meeting_notify_cursors (D-11, D-20, A5): one row per meeting, the id of the last
  `meeting_changes` row the worker's `meeting_notify` job turned into notices. It advances only
  past a fully processed burst; `meeting_changes` itself is never updated. FK CASCADE.
- meeting_notices (D-20, A4): the notices' dedupe ledger. A notice is written only when its row
  (user_id, meeting_id, occurrence_date, kind, variant) is new (uq_meeting_notices_key, INSERT
  … ON CONFLICT DO NOTHING in the job's transaction); `prune` drops rows older than 30 days
  (ix_meeting_notices_created_at). AUTOINCREMENT; both FKs cascade.
- outbound_telegram.expires_at and outbound_telegram.quiet_bypass (D-22, D-24, A7): a meeting
  DM's row carries the occurrence's start as `expires_at` (UTC, NULL = no expiry; the claim
  fails a pending row `expired` once it passed) and `quiet_bypass` (BOOLEAN NOT NULL DEFAULT
  false, so queued rows keep the quiet hours) for the 15-minute reminder that may cross the
  quiet hours. Plain in-place ADD COLUMN, no rebuild.
- calendar_feeds (D-26, CAL-06): one calendar subscription per user (`user_id` PK, FK users ON
  DELETE CASCADE). Only the sha256 of the `ulcal_` token is stored (`token_sha256` VARCHAR(64),
  uq_calendar_feeds_token_sha256, the lookup index); `last_fetched_at` is NULL until the first
  fetch and touched at most once an hour.
- notifications (D-21): rebuilt once, last in `upgrade()` and first in `downgrade()`: the
  event-or-reminder CHECK gains the five meeting reasons (`_CHECK_CALENDAR`), plus nullable
  `meeting_id` (fk_notifications_meeting_id_meetings, ON DELETE SET NULL) and `payload_json`.
  AUTOINCREMENT and the `sqlite_sequence` mark are kept (0019's recipe). The downgrade deletes
  the meeting notices first, then restores 0019's CHECK text exactly.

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

from collections.abc import Callable, Sequence

import sqlalchemy as sa
from alembic import op
from alembic.operations import BatchOperations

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
            "action = 'skip' OR start_local IS NOT NULL",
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


# --- outbound_telegram meeting DM columns (D-22, D-24, A7) -------------------------------


def _telegram_columns_up() -> None:
    # outbound_telegram is not an FTS table: plain in-place ADD COLUMN, no batch rebuild.
    op.add_column(
        "outbound_telegram", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "outbound_telegram",
        sa.Column("quiet_bypass", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def _telegram_columns_down() -> None:
    op.drop_column("outbound_telegram", "quiet_bypass")
    op.drop_column("outbound_telegram", "expires_at")


# --- the meeting_notify job's cursors and ledger (D-20, A4, A5) ----------------------------


def _notify_tables_up() -> None:
    op.create_table(
        "meeting_notify_cursors",
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("last_change_id", sa.Integer(), nullable=False),
    )
    op.create_table(
        "meeting_notices",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "meeting_id",
            sa.Integer(),
            sa.ForeignKey("meetings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("occurrence_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("variant", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id",
            "meeting_id",
            "occurrence_date",
            "kind",
            "variant",
            name="uq_meeting_notices_key",
        ),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_meeting_notices_created_at", "meeting_notices", ["created_at"])


def _notify_tables_down() -> None:
    op.drop_index("ix_meeting_notices_created_at", table_name="meeting_notices")
    op.drop_table("meeting_notices")
    op.drop_table("meeting_notify_cursors")


# --- calendar_feeds: the calendar subscription (D-26, D-36) --------------------------------


def _feeds_up() -> None:
    op.create_table(
        "calendar_feeds",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("token_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("token_sha256", name="uq_calendar_feeds_token_sha256"),
    )


def _feeds_down() -> None:
    op.drop_table("calendar_feeds")


# --- notifications: the meeting notices (D-21, D-36) -----------------------------------------
# One batch rebuild of `notifications` only (no FTS, no triggers, nothing references it; never
# `tickets` or `comments`): the event-or-reminder CHECK gains the five meeting reasons, and the
# table gains `meeting_id` (FK meetings ON DELETE SET NULL, so a notice outlives its meeting) and
# `payload_json` (the details the bell and Telegram word the notice from). Both are nullable, so
# the 0019 release, which names its columns, still reads and writes the table during the deploy
# swap. The helpers are copied from 0019 (a migration imports no app code).

_NOTIFICATIONS_CHECK = "ck_notifications_event_or_reminder"
# _CHECK_PREV must equal the CHECK text at the down revision (0019's `_CHECK_DAILY`), and
# _CHECK_CALENDAR must keep every reason it has. `models/notification.py` carries
# _CHECK_CALENDAR exactly (`test_layering.py`).
_CHECK_PREV = (
    "event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined', 'daily_reminder')"
)
MEETING_REASONS = (
    "meeting_created",
    "meeting_changed",
    "meeting_cancelled",
    "meeting_reminder",
    "meeting_rsvp",
)
_CHECK_CALENDAR = (
    "event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined', 'daily_reminder', "
    "'meeting_created', 'meeting_changed', 'meeting_cancelled', 'meeting_reminder', "
    "'meeting_rsvp')"
)
_FK_MEETING = "fk_notifications_meeting_id_meetings"


def _notifications_sequence(bind: sa.engine.Connection) -> int | None:
    """The `sqlite_sequence` mark of `notifications`, or None (no such table, or no row)."""
    has_sequence = bind.execute(
        sa.text("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sqlite_sequence'")
    ).first()
    if has_sequence is None:
        return None
    return bind.execute(
        sa.text("SELECT seq FROM sqlite_sequence WHERE name = 'notifications'")
    ).scalar()


def _rebuild_notifications(
    check: str, extra: Callable[[BatchOperations], None] | None = None
) -> None:
    """Rebuild `notifications` (the 0019 way) with the event-or-reminder CHECK set to `check`,
    running `extra(b)` inside the same batch (one rebuild for the CHECK and the columns). Rows,
    the other columns, indexes and FK cascades survive; the CHECK keeps its name.

    A batch rebuild drops AUTOINCREMENT unless told, and its drop-and-rename resets the
    `sqlite_sequence` mark to max(id), so a deleted top row's id would be handed out again (the
    Telegram watermark relies on ids never coming back). So the flag is read from the live DDL,
    and the mark ends at max(saved, current)."""
    bind = op.get_bind()
    ddl = bind.execute(
        sa.text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'notifications'")
    ).scalar()
    autoincrement = "AUTOINCREMENT" in (ddl or "").upper()
    table_kwargs = {"sqlite_autoincrement": True} if autoincrement else {}
    saved = _notifications_sequence(bind)
    with op.batch_alter_table("notifications", recreate="always", table_kwargs=table_kwargs) as b:
        if extra is not None:
            extra(b)
        b.drop_constraint(_NOTIFICATIONS_CHECK, type_="check")
        b.create_check_constraint(_NOTIFICATIONS_CHECK, check)
    if saved is None:
        return
    current = _notifications_sequence(bind)
    if current is None:
        bind.execute(
            sa.text("INSERT INTO sqlite_sequence (name, seq) VALUES ('notifications', :seq)"),
            {"seq": saved},
        )
    elif current < saved:
        bind.execute(
            sa.text("UPDATE sqlite_sequence SET seq = :seq WHERE name = 'notifications'"),
            {"seq": saved},
        )


def _add_meeting_columns(b: BatchOperations) -> None:
    b.add_column(sa.Column("meeting_id", sa.Integer(), nullable=True))
    b.add_column(sa.Column("payload_json", sa.JSON(), nullable=True))
    b.create_foreign_key(_FK_MEETING, "meetings", ["meeting_id"], ["id"], ondelete="SET NULL")


def _drop_meeting_columns(b: BatchOperations) -> None:
    b.drop_constraint(_FK_MEETING, type_="foreignkey")
    b.drop_column("payload_json")
    b.drop_column("meeting_id")


def _notifications_up() -> None:
    _rebuild_notifications(_CHECK_CALENDAR, _add_meeting_columns)


def _notifications_down() -> None:
    # The 0019 CHECK refuses these reasons without an event, so their notices go first.
    reasons = ", ".join(f"'{r}'" for r in MEETING_REASONS)
    # Their DMs still waiting go too (R1 IN-05): the 0019 sender knows no `expires_at`, so it
    # would deliver a reminder after its call started. Sent and failed rows stay as history.
    op.execute(
        "DELETE FROM outbound_telegram WHERE kind = 'dm' AND status IN ('pending', 'sending')"
        f" AND notification_id IN (SELECT id FROM notifications WHERE reason IN ({reasons}))"
    )
    op.execute(f"DELETE FROM notifications WHERE reason IN ({reasons})")
    _rebuild_notifications(_CHECK_PREV, _drop_meeting_columns)


def upgrade() -> None:
    _users_timezone_up()
    _meetings_up()
    _meeting_prefs_up()
    _notify_tables_up()
    _telegram_columns_up()
    _feeds_up()
    # Last: the FK needs `meetings`. Later sections go before this line.
    _notifications_up()


def downgrade() -> None:
    # First: the FK names `meetings`. Later sections go after this line.
    _notifications_down()
    _feeds_down()
    _telegram_columns_down()
    _notify_tables_down()
    _meeting_prefs_down()
    _meetings_down()
    _users_timezone_down()
