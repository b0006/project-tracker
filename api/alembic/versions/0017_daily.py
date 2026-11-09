"""flow: runtime WIP limits, per-person overrides, their history and the async daily (Phase 5.4)

D-01, D-01a, D-01b, D-01c, D-08 and D-27.

- team_settings: exactly one row (ck_team_settings_single_row, `id = 1`), seeded here with
  revision 1. `wip_person_limit`, `wip_blocked_extra` and `wip_review_limit` are the lead's
  runtime WIP limits; NULL means "use the env default" (`WIP_PERSON_LIMIT`, `WIP_BLOCKED_EXTRA`,
  `WIP_REVIEW_LIMIT`). Each stored value is backed by a range CHECK (1..5, 0..3, 1..20, the
  ranges of `core/wip.py`). `revision` is the optimistic-concurrency counter bumped on every
  effective change; `updated_at` / `updated_by` name the last change.
- team_settings_overrides: one row per person with a personal WIP limit (D-01c), keyed by
  `user_id`, the limit 1..5 (ck_team_settings_overrides_limit). Removing the override deletes
  the row. A deactivated user's row stays stored but is ignored.
- team_settings_changes: the append-only history (D-01b), one row per changed field
  (`wip_person_limit`, `wip_blocked_extra`, `wip_review_limit` or `override:<user_id>`), old and
  new value (NULL = the env default, or no override), who and when. AUTOINCREMENT, so an id is
  never reused; UPDATE and DELETE are refused by the two triggers below (the 0011 form, mirrored
  in `tests/conftest.py`).
- daily_posts: the async daily (D-08, D-10, D-11), one row per person per `TEAM_TZ` day
  (uq_daily_posts_user_day), with the three sections Progress / Blocker / Help as Markdown text
  (NOT NULL, default ''), the optimistic `revision`, `created_at` (the first save, `posted_at`)
  and `updated_at` (the last). AUTOINCREMENT, so an id is never reused. `on_time` is derived on
  read from `created_at` and `DAILY_DUE_TIME`, never stored. ix_daily_posts_day serves the day view.
- daily_post_tickets: derived from the text on every save, one row per (post, ticket, section)
  the sections name (ck_daily_post_tickets_section), so blocker mentions are queryable without
  re-parsing (ix_daily_post_tickets_ticket_section). Both FKs ON DELETE CASCADE: deleting a
  ticket removes its link rows and keeps the post, whose key then reads as plain text.

- notifications: the same-named CHECK ck_notifications_event_or_reminder is widened to
  `event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined', 'daily_reminder')`: the
  13:00 bell reminder for a member who has not posted today's daily is the third event-less reason
  (D-16). The table is rebuilt in batch mode the way 0015 did (allowed there only, as in 0012 and
  0015: no FTS, no triggers, nothing references it), which needs foreign keys off, as
  `alembic/env.py` runs them. Every row, `subject_user_id`, the three ix_notifications_* indexes
  and the FK cascades survive, and (D-27) so do an AUTOINCREMENT flag and its `sqlite_sequence`
  high-water mark. The downgrade deletes the `daily_reminder` rows first and restores the
  previous CHECK.

This file is the whole Phase 5.4 schema, and only the D-27 rebase renumbers it. `notifications` is
the only table it rebuilds: it never rebuilds `tickets` or `comments` (no batch mode on them), so
their FTS triggers survive.

Timestamps are DateTime(timezone=True); the models wrap them in UTCDateTime. No app import.

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-09

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOTIFICATIONS_CHECK = "ck_notifications_event_or_reminder"
# _CHECK_PREV must equal the CHECK text at the down revision, and _CHECK_DAILY must keep every
# reason it has.
_CHECK_PREV = "event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined')"
_CHECK_DAILY = (
    "event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined', 'daily_reminder')"
)
# D-27: Phase 6 makes notifications AUTOINCREMENT (its Telegram watermark). A batch rebuild
# silently drops AUTOINCREMENT unless told (RESEARCH Pitfall 1), and its drop-and-rename resets
# the `sqlite_sequence` mark to max(id), so a deleted top row's id would be handed out again.
# `_rebuild_notifications` keeps both from the live table by itself; it may stay {} at the
# rebase ({"sqlite_autoincrement": True} is harmless), and anything set here is added.
_NOTIFICATIONS_TABLE_KWARGS: dict = {}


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


def _rebuild_notifications(check: str) -> None:
    """Rebuild `notifications` (the 0015 way) with the event-or-reminder CHECK set to `check`.
    Rows, columns, indexes and FK cascades survive; the CHECK keeps its name. D-27: an
    AUTOINCREMENT table stays AUTOINCREMENT, and its `sqlite_sequence` mark ends at
    max(saved, current), so no id is ever reused."""
    bind = op.get_bind()
    ddl = bind.execute(
        sa.text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'notifications'")
    ).scalar()
    table_kwargs = dict(_NOTIFICATIONS_TABLE_KWARGS)
    if "AUTOINCREMENT" in (ddl or "").upper():
        table_kwargs["sqlite_autoincrement"] = True
    saved = _notifications_sequence(bind)
    with op.batch_alter_table("notifications", recreate="always", table_kwargs=table_kwargs) as b:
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


def upgrade() -> None:
    op.create_table(
        "team_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("wip_person_limit", sa.Integer(), nullable=True),
        sa.Column("wip_blocked_extra", sa.Integer(), nullable=True),
        sa.Column("wip_review_limit", sa.Integer(), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_team_settings_single_row"),
        sa.CheckConstraint(
            "wip_person_limit IS NULL OR wip_person_limit BETWEEN 1 AND 5",
            name="ck_team_settings_person_limit",
        ),
        sa.CheckConstraint(
            "wip_blocked_extra IS NULL OR wip_blocked_extra BETWEEN 0 AND 3",
            name="ck_team_settings_blocked_extra",
        ),
        sa.CheckConstraint(
            "wip_review_limit IS NULL OR wip_review_limit BETWEEN 1 AND 20",
            name="ck_team_settings_review_limit",
        ),
    )
    op.execute("INSERT INTO team_settings (id, revision) VALUES (1, 1)")
    op.create_table(
        "team_settings_overrides",
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True, autoincrement=False
        ),
        sa.Column("wip_person_limit", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.CheckConstraint(
            "wip_person_limit BETWEEN 1 AND 5", name="ck_team_settings_overrides_limit"
        ),
    )
    op.create_table(
        "team_settings_changes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("field", sa.String(length=40), nullable=False),
        sa.Column("old_value", sa.Integer(), nullable=True),
        sa.Column("new_value", sa.Integer(), nullable=True),
        sa.Column("changed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index(
        "ix_team_settings_changes_changed_at", "team_settings_changes", ["changed_at"]
    )
    op.execute(
        "CREATE TRIGGER team_settings_changes_no_update "
        "BEFORE UPDATE ON team_settings_changes "
        "BEGIN SELECT RAISE(ABORT, 'team_settings_changes is append-only'); END;"
    )
    op.execute(
        "CREATE TRIGGER team_settings_changes_no_delete "
        "BEFORE DELETE ON team_settings_changes "
        "BEGIN SELECT RAISE(ABORT, 'team_settings_changes is append-only'); END;"
    )
    op.create_table(
        "daily_posts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("progress_md", sa.Text(), nullable=False, server_default=""),
        sa.Column("blocker_md", sa.Text(), nullable=False, server_default=""),
        sa.Column("help_md", sa.Text(), nullable=False, server_default=""),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "day", name="uq_daily_posts_user_day"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_daily_posts_day", "daily_posts", ["day"])
    op.create_table(
        "daily_post_tickets",
        sa.Column(
            "post_id",
            sa.Integer(),
            sa.ForeignKey("daily_posts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("section", sa.String(length=10), primary_key=True),
        sa.CheckConstraint(
            "section IN ('progress', 'blocker', 'help')", name="ck_daily_post_tickets_section"
        ),
    )
    op.create_index(
        "ix_daily_post_tickets_ticket_section", "daily_post_tickets", ["ticket_id", "section"]
    )
    # Existing rows survive the rebuild (0015 precedent); the CHECK keeps its name.
    _rebuild_notifications(_CHECK_DAILY)


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE reason = 'daily_reminder'")
    _rebuild_notifications(_CHECK_PREV)
    op.drop_index("ix_daily_post_tickets_ticket_section", table_name="daily_post_tickets")
    op.drop_table("daily_post_tickets")
    op.drop_index("ix_daily_posts_day", table_name="daily_posts")
    op.drop_table("daily_posts")
    op.execute("DROP TRIGGER IF EXISTS team_settings_changes_no_delete")
    op.execute("DROP TRIGGER IF EXISTS team_settings_changes_no_update")
    op.drop_index("ix_team_settings_changes_changed_at", table_name="team_settings_changes")
    op.drop_table("team_settings_changes")
    op.drop_table("team_settings_overrides")
    op.drop_table("team_settings")
