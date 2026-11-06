"""tickets, comments, attachments, watchers, activity_events, notifications + FTS5

Revision ID: 0002
Revises: 0001
Create Date: 2026-04-20

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tickets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("body_md", sa.Text(), nullable=False, server_default=""),
        sa.Column("area", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("priority", sa.String(length=10), nullable=False, server_default="MEDIUM"),
        sa.Column("type", sa.String(length=20), nullable=False, server_default="TASK"),
        sa.Column("assignee_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reporter_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=False),
        sa.Column("labels", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_tickets_area", "tickets", ["area"])
    op.create_index("ix_tickets_status", "tickets", ["status"])
    op.create_index("ix_tickets_assignee_id", "tickets", ["assignee_id"])
    op.create_index("ix_tickets_reporter_id", "tickets", ["reporter_id"])
    op.create_index("ix_tickets_status_updated", "tickets", ["status", "updated_at"])

    op.create_table(
        "comments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=False),
        sa.Column("body_md", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_comments_ticket_id", "comments", ["ticket_id"])
    op.create_index("ix_comments_author_id", "comments", ["author_id"])

    op.create_table(
        "attachments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=True),
        sa.Column("comment_id", sa.Integer(), sa.ForeignKey("comments.id", ondelete="CASCADE"), nullable=True),
        sa.Column("uploader_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=False),
        sa.Column("filename", sa.String(length=500), nullable=False),
        sa.Column("stored_path", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=120), nullable=False, server_default="application/octet-stream"),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "ticket_id IS NOT NULL OR comment_id IS NOT NULL",
            name="ck_attachment_target",
        ),
    )
    op.create_index("ix_attachments_ticket_id", "attachments", ["ticket_id"])
    op.create_index("ix_attachments_comment_id", "attachments", ["comment_id"])
    op.create_index("ix_attachments_stored_path", "attachments", ["stored_path"], unique=True)

    op.create_table(
        "watchers",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "activity_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_activity_events_ticket_id", "activity_events", ["ticket_id"])
    op.create_index("ix_activity_events_actor_id", "activity_events", ["actor_id"])
    op.create_index("ix_activity_events_kind", "activity_events", ["kind"])
    op.create_index("ix_activity_events_created_at", "activity_events", ["created_at"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("activity_events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_event_id", "notifications", ["event_id"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])

    # FTS5 virtual tables + sync triggers. Keep them dialect-local to sqlite.
    if op.get_bind().dialect.name == "sqlite":
        op.execute(
            "CREATE VIRTUAL TABLE tickets_fts USING fts5("
            "title, body_md, content='tickets', content_rowid='id', "
            "tokenize='porter unicode61')"
        )
        op.execute(
            "CREATE VIRTUAL TABLE comments_fts USING fts5("
            "body_md, content='comments', content_rowid='id', "
            "tokenize='porter unicode61')"
        )
        # Sync triggers for tickets
        op.execute(
            """
            CREATE TRIGGER tickets_ai AFTER INSERT ON tickets BEGIN
              INSERT INTO tickets_fts(rowid, title, body_md) VALUES (new.id, new.title, new.body_md);
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER tickets_ad AFTER DELETE ON tickets BEGIN
              INSERT INTO tickets_fts(tickets_fts, rowid, title, body_md)
              VALUES ('delete', old.id, old.title, old.body_md);
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER tickets_au AFTER UPDATE ON tickets BEGIN
              INSERT INTO tickets_fts(tickets_fts, rowid, title, body_md)
              VALUES ('delete', old.id, old.title, old.body_md);
              INSERT INTO tickets_fts(rowid, title, body_md) VALUES (new.id, new.title, new.body_md);
            END
            """
        )
        # Sync triggers for comments
        op.execute(
            """
            CREATE TRIGGER comments_ai AFTER INSERT ON comments BEGIN
              INSERT INTO comments_fts(rowid, body_md) VALUES (new.id, new.body_md);
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER comments_ad AFTER DELETE ON comments BEGIN
              INSERT INTO comments_fts(comments_fts, rowid, body_md)
              VALUES ('delete', old.id, old.body_md);
            END
            """
        )
        op.execute(
            """
            CREATE TRIGGER comments_au AFTER UPDATE ON comments BEGIN
              INSERT INTO comments_fts(comments_fts, rowid, body_md)
              VALUES ('delete', old.id, old.body_md);
              INSERT INTO comments_fts(rowid, body_md) VALUES (new.id, new.body_md);
            END
            """
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        for trig in (
            "tickets_ai", "tickets_ad", "tickets_au",
            "comments_ai", "comments_ad", "comments_au",
        ):
            op.execute(f"DROP TRIGGER IF EXISTS {trig}")
        op.execute("DROP TABLE IF EXISTS tickets_fts")
        op.execute("DROP TABLE IF EXISTS comments_fts")
    op.drop_index("ix_notifications_created_at", table_name="notifications")
    op.drop_index("ix_notifications_event_id", table_name="notifications")
    op.drop_index("ix_notifications_user_id", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_activity_events_created_at", table_name="activity_events")
    op.drop_index("ix_activity_events_kind", table_name="activity_events")
    op.drop_index("ix_activity_events_actor_id", table_name="activity_events")
    op.drop_index("ix_activity_events_ticket_id", table_name="activity_events")
    op.drop_table("activity_events")
    op.drop_table("watchers")
    op.drop_index("ix_attachments_stored_path", table_name="attachments")
    op.drop_index("ix_attachments_comment_id", table_name="attachments")
    op.drop_index("ix_attachments_ticket_id", table_name="attachments")
    op.drop_table("attachments")
    op.drop_index("ix_comments_author_id", table_name="comments")
    op.drop_index("ix_comments_ticket_id", table_name="comments")
    op.drop_table("comments")
    op.drop_index("ix_tickets_status_updated", table_name="tickets")
    op.drop_index("ix_tickets_reporter_id", table_name="tickets")
    op.drop_index("ix_tickets_assignee_id", table_name="tickets")
    op.drop_index("ix_tickets_status", table_name="tickets")
    op.drop_index("ix_tickets_area", table_name="tickets")
    op.drop_table("tickets")
