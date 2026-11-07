"""reports and mentions: weekly_reports, weekly_report_submissions, notifications.reason (D-25)

- weekly_reports: the member's mutable Friday draft, one per (user_id, cycle_id)
  (uq_weekly_reports_user_cycle). `revision` is the optimistic-concurrency counter bumped on every
  save (D-06); `submitted_at` is the latest submission, NULL until the first one.
- weekly_report_submissions: the immutable snapshot of each submit, versions 1, 2, … per report
  (uq_weekly_report_submissions_version), indexed by (cycle_id, user_id) for the team report.
  Two BEFORE UPDATE / BEFORE DELETE triggers abort any change, so the database itself refuses to
  rewrite or remove a submitted report, not only the service code (D-07, D-10).
- notifications.reason: why a notification was sent (mention > review_requested > assigned >
  watching, D-21), NOT NULL with the default 'watching' for every existing row.

No batch mode: two new tables and one plain `op.add_column` on notifications (not an FTS table);
tickets and comments and their FTS triggers are untouched. The new FKs have no ON DELETE clause:
users and cycles are never deleted, a cascade from weekly_reports would collide with the DELETE
trigger, and SQLite reflection does not report inline REFERENCES options (0009). Timestamps are
DateTime(timezone=True); the models wrap them in UTCDateTime. No app import.

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-07

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "weekly_reports",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("cycle_id", sa.Integer(), sa.ForeignKey("cycles.id"), nullable=False),
        sa.Column("done_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("planned_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("problems_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "cycle_id", name="uq_weekly_reports_user_cycle"),
    )
    op.create_table(
        "weekly_report_submissions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("weekly_reports.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("cycle_id", sa.Integer(), sa.ForeignKey("cycles.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("done_text", sa.Text(), nullable=False),
        sa.Column("planned_text", sa.Text(), nullable=False),
        sa.Column("problems_text", sa.Text(), nullable=False),
        sa.Column("rendered_text", sa.Text(), nullable=False),
        sa.Column("ticket_refs_json", sa.JSON(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.UniqueConstraint("report_id", "version", name="uq_weekly_report_submissions_version"),
    )
    op.create_index(
        "ix_weekly_report_submissions_cycle_user",
        "weekly_report_submissions",
        ["cycle_id", "user_id"],
    )
    op.execute(
        "CREATE TRIGGER weekly_report_submissions_no_update "
        "BEFORE UPDATE ON weekly_report_submissions "
        "BEGIN SELECT RAISE(ABORT, 'weekly_report_submissions is append-only'); END;"
    )
    op.execute(
        "CREATE TRIGGER weekly_report_submissions_no_delete "
        "BEFORE DELETE ON weekly_report_submissions "
        "BEGIN SELECT RAISE(ABORT, 'weekly_report_submissions is append-only'); END;"
    )
    op.add_column(
        "notifications",
        sa.Column("reason", sa.String(length=20), nullable=False, server_default="watching"),
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS weekly_report_submissions_no_delete")
    op.execute("DROP TRIGGER IF EXISTS weekly_report_submissions_no_update")
    op.drop_index("ix_weekly_report_submissions_cycle_user", "weekly_report_submissions")
    op.drop_table("weekly_report_submissions")
    op.drop_table("weekly_reports")
    # SQLite >= 3.35 drops a plain column in place (no rebuild).
    op.drop_column("notifications", "reason")
