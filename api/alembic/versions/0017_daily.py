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

This file is the whole Phase 5.4 schema: a later plan of the phase widens the notifications
CHECK in this same unreleased file, and only the D-27 rebase renumbers
it. It never rebuilds `tickets` or `comments` (no batch mode anywhere), so their FTS triggers
survive.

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


def downgrade() -> None:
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
